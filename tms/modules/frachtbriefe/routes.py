from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ...db import get_db
from ...web import benutzer_von, templates
from .auswertung import alle_gruenen_uebernehmen, importiere_belege, offene, uebernehmen
from .models import Beleg, Vorschlag

router = APIRouter(prefix="/frachtbriefe")


def _seite(request, db, meldung=None, fehler=None):
    erledigt = db.scalars(select(Vorschlag).options(selectinload(Vorschlag.beleg), selectinload(Vorschlag.abschnitt))
                          .where(Vorschlag.status != "offen").order_by(Vorschlag.bearbeitet_am.desc()).limit(50)).all()
    return templates.TemplateResponse(request, "frachtbriefe.html", dict(
        offen=offene(db), erledigt=erledigt, meldung=meldung, fehler=fehler or []))


@router.get("", response_class=HTMLResponse)
def uebersicht(request: Request, db: Session = Depends(get_db)):
    return _seite(request, db)


@router.post("/import", response_class=HTMLResponse)
async def hochladen(request: Request, datei: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        erg = importiere_belege(db, await datei.read(), datei.filename or "belege.json", benutzer_von(request))
    except Exception as e:  # noqa: BLE001
        db.rollback()
        return _seite(request, db, fehler=[f"Datei nicht lesbar: {e}"])
    meldung = f"{erg.belege} Belege eingelesen, {erg.vorschlaege} Vorschläge"
    if erg.ohne_zuordnung:
        meldung += f", {erg.ohne_zuordnung} ohne passende Tour"
    return _seite(request, db, meldung=meldung + ".", fehler=erg.fehler)


@router.post("/vorschlag/{vid}/uebernehmen")
def eins_uebernehmen(request: Request, vid: int, db: Session = Depends(get_db)):
    v = db.get(Vorschlag, vid)
    if v is None:
        raise HTTPException(404)
    grund = uebernehmen(db, v, benutzer_von(request))
    if grund:
        db.rollback()
        return _seite(request, db, fehler=[f"Nicht übernommen: {grund}"])
    db.commit()
    return RedirectResponse("/frachtbriefe", status_code=303)


@router.post("/vorschlag/{vid}/verwerfen")
def verwerfen(request: Request, vid: int, db: Session = Depends(get_db)):
    v = db.get(Vorschlag, vid)
    if v is None:
        raise HTTPException(404)
    v.status, v.bearbeitet_von, v.bearbeitet_am = "verworfen", benutzer_von(request), datetime.now()
    db.commit()
    return RedirectResponse("/frachtbriefe", status_code=303)


@router.post("/gruene", response_class=HTMLResponse)
def gruene(request: Request, db: Session = Depends(get_db)):
    ok, nicht = alle_gruenen_uebernehmen(db, benutzer_von(request))
    return _seite(request, db, meldung=f"{ok} Werte übernommen." + (f" {nicht} gingen nicht." if nicht else ""))


@router.get("/beleg/{bid}", response_class=HTMLResponse)
def beleg(request: Request, bid: int, db: Session = Depends(get_db)):
    b = db.get(Beleg, bid)
    if b is None:
        raise HTTPException(404)
    return templates.TemplateResponse(request, "beleg.html", dict(b=b))
