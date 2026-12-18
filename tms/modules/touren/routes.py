from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import extract, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ...config import EXPORT_ORDNER
from ...core.models import Abschnitt, Aenderung, Importlauf, Tour, Transportauftrag
from ...core.protokoll import setze
from ...db import get_db
from ...web import benutzer_von, templates
from .importer import importiere

router = APIRouter()


def _zeit_eingabe(v: str | None) -> datetime | None:
    v = (v or "").strip()
    if not v:
        return None
    for fmt in ("%Y-%m-%dT%H:%M", "%d.%m.%Y %H:%M", "%d.%m.%y %H:%M"):
        try:
            return datetime.strptime(v, fmt)
        except ValueError:
            pass
    raise HTTPException(400, f"Zeit nicht lesbar: {v}")


def _leer_zu_none(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


# ------------------------------------------------------------------ Liste
@router.get("/touren", response_class=HTMLResponse)
def touren_liste(request: Request, monat: str | None = None, id_karte: str | None = None, q: str | None = None,
                 nur_offen: bool = False, db: Session = Depends(get_db)):
    if not monat:
        letzte = db.scalar(select(func.max(Tour.beginn)))
        monat = (letzte or datetime.now()).strftime("%Y-%m")
    jahr, mon = (int(x) for x in monat.split("-"))
    stmt = (select(Tour).options(selectinload(Tour.abschnitte).selectinload(Abschnitt.auftraege))
            .where(extract("year", Tour.beginn) == jahr, extract("month", Tour.beginn) == mon)
            .order_by(Tour.beginn))
    if id_karte:
        stmt = stmt.where(Tour.id_karte == id_karte)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Tour.nummer.like(like), Tour.kennzeichen.like(like), Tour.fahrer_name.like(like),
                              Tour.abschnitte.any(Abschnitt.auftraege.any(or_(
                                  Transportauftrag.nummer.like(like), Transportauftrag.wab.like(like),
                                  Transportauftrag.frachtbrief.like(like))))))
    touren = db.scalars(stmt).unique().all()
    if nur_offen:
        touren = [t for t in touren if not t.ist_vollstaendig]
    monate = sorted({b.strftime("%Y-%m") for (b,) in db.execute(select(Tour.beginn).where(Tour.beginn.is_not(None)))},
                    reverse=True)
    karten = [k for (k,) in db.execute(select(Tour.id_karte).distinct().where(Tour.id_karte.is_not(None)).order_by(Tour.id_karte))]
    summe = sum((t.preis or 0) for t in touren)
    km = sum((t.gesamt_km or 0) for t in touren)
    return templates.TemplateResponse(request, "touren_liste.html", dict(
        touren=touren, monat=monat, monate=monate or [monat], karten=karten, id_karte=id_karte or "",
        q=q or "", nur_offen=nur_offen, summe=summe, km=km))


# ------------------------------------------------------------------ Detail und Bearbeiten
def _lade_tour(db: Session, tour_id: int) -> Tour:
    tour = db.scalar(select(Tour).options(selectinload(Tour.abschnitte).selectinload(Abschnitt.auftraege))
                     .where(Tour.id == tour_id))
    if tour is None:
        raise HTTPException(404, "Tour nicht gefunden")
    return tour


@router.get("/touren/{tour_id}", response_class=HTMLResponse)
def tour_detail(request: Request, tour_id: int, db: Session = Depends(get_db)):
    tour = _lade_tour(db, tour_id)
    verlauf = db.scalars(select(Aenderung).where(Aenderung.tour_id == tour_id)
                         .order_by(Aenderung.zeitpunkt.desc(), Aenderung.id.desc()).limit(50)).all()
    return templates.TemplateResponse(request, "tour_detail.html", dict(tour=tour, verlauf=verlauf))


@router.post("/touren/{tour_id}/kopf", response_class=HTMLResponse)
def tour_kopf_speichern(request: Request, tour_id: int, fahrer_name: str = Form(""),
                        kennzeichen_anhaenger: str = Form(""), notiz: str = Form(""), db: Session = Depends(get_db)):
    tour = _lade_tour(db, tour_id)
    wer = benutzer_von(request)
    for feld, wert in (("fahrer_name", fahrer_name), ("kennzeichen_anhaenger", kennzeichen_anhaenger), ("notiz", notiz)):
        setze(db, tour, feld, _leer_zu_none(wert), quelle="hand", benutzer=wer)
    db.commit()
    return RedirectResponse(f"/touren/{tour_id}", status_code=303)


@router.post("/abschnitt/{abschnitt_id}", response_class=HTMLResponse)
def abschnitt_speichern(request: Request, abschnitt_id: int, abfahrt_ist: str = Form(""), ankunft_ist: str = Form(""),
                        db: Session = Depends(get_db)):
    a = db.get(Abschnitt, abschnitt_id)
    if a is None:
        raise HTTPException(404)
    wer = benutzer_von(request)
    setze(db, a, "abfahrt_ist", _zeit_eingabe(abfahrt_ist), quelle="hand", benutzer=wer)
    setze(db, a, "ankunft_ist", _zeit_eingabe(ankunft_ist), quelle="hand", benutzer=wer)
    db.commit()
    return RedirectResponse(f"/touren/{a.tour_id}#abschnitt-{a.nr}", status_code=303)


@router.post("/auftrag/{auftrag_id}", response_class=HTMLResponse)
def auftrag_speichern(request: Request, auftrag_id: int, wab: str = Form(""), ccc: str = Form(""),
                      bemerkung: str = Form(""), db: Session = Depends(get_db)):
    t = db.get(Transportauftrag, auftrag_id)
    if t is None:
        raise HTTPException(404)
    wer = benutzer_von(request)
    for feld, wert in (("wab", wab), ("ccc", ccc), ("bemerkung", bemerkung)):
        setze(db, t, feld, _leer_zu_none(wert), quelle="hand", benutzer=wer)
    db.commit()
    return RedirectResponse(f"/touren/{t.abschnitt.tour_id}#abschnitt-{t.abschnitt.nr}", status_code=303)


# ------------------------------------------------------------------ Import
@router.get("/import", response_class=HTMLResponse)
def import_seite(request: Request, db: Session = Depends(get_db)):
    laeufe = db.scalars(select(Importlauf).order_by(Importlauf.id.desc()).limit(20)).all()
    wartend = sorted(p.name for p in EXPORT_ORDNER.glob("*.xml"))
    return templates.TemplateResponse(request, "import.html", dict(
        laeufe=laeufe, ergebnisse=None, ordner=str(EXPORT_ORDNER), wartend=wartend))


def _ergebnis_seite(request, db, ergebnisse):
    laeufe = db.scalars(select(Importlauf).order_by(Importlauf.id.desc()).limit(20)).all()
    wartend = sorted(p.name for p in EXPORT_ORDNER.glob("*.xml"))
    return templates.TemplateResponse(request, "import.html", dict(
        laeufe=laeufe, ergebnisse=ergebnisse, ordner=str(EXPORT_ORDNER), wartend=wartend))


@router.post("/import", response_class=HTMLResponse)
async def import_hochladen(request: Request, dateien: list[UploadFile] = File(...), db: Session = Depends(get_db)):
    wer = benutzer_von(request)
    ergebnisse = []
    for d in dateien:
        roh = await d.read()
        try:
            ergebnisse.append(importiere(db, roh, d.filename or "upload.xml", wer))
        except Exception as e:  # noqa: BLE001 - Fehler pro Datei anzeigen, Rest weiter einlesen
            db.rollback()
            ergebnisse.append({"dateiname": d.filename, "fehler": str(e)})
    return _ergebnis_seite(request, db, ergebnisse)


@router.post("/import/ordner", response_class=HTMLResponse)
def import_ordner(request: Request, db: Session = Depends(get_db)):
    wer = benutzer_von(request)
    erledigt = EXPORT_ORDNER / "eingelesen"
    erledigt.mkdir(exist_ok=True)
    ergebnisse = []
    # nach Änderungsdatum, damit der neueste Export zuletzt kommt
    for p in sorted(EXPORT_ORDNER.glob("*.xml"), key=lambda p: p.stat().st_mtime):
        try:
            ergebnisse.append(importiere(db, p.read_bytes(), p.name, wer))
            ziel = erledigt / p.name
            if ziel.exists():
                ziel = erledigt / f"{p.stem}_{datetime.now():%Y%m%d%H%M%S}{p.suffix}"
            p.replace(ziel)
        except Exception as e:  # noqa: BLE001
            db.rollback()
            ergebnisse.append({"dateiname": p.name, "fehler": str(e)})
    return _ergebnis_seite(request, db, ergebnisse)


# ------------------------------------------------------------------ Protokoll
@router.get("/protokoll", response_class=HTMLResponse)
def protokoll(request: Request, db: Session = Depends(get_db)):
    eintraege = db.scalars(select(Aenderung).order_by(Aenderung.id.desc()).limit(300)).all()
    nummern = dict(db.execute(select(Tour.id, Tour.nummer)).all())
    return templates.TemplateResponse(request, "protokoll.html", dict(eintraege=eintraege, nummern=nummern))
