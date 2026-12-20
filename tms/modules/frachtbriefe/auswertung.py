"""Belege einlesen, Touren zuordnen, prüfen und übernehmen.

Vorrang der Quellen (höher gewinnt, Handeinträge werden nie überschrieben):
    hand > hofzettel (bringen = Ankunft) > frachtbrief > hofzettel_holen (Abholung = ungefähre Abfahrt)
"""
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ...core.models import Abschnitt, Tour, Transportauftrag
from ...core.protokoll import setze
from .models import Beleg, Vorschlag

RANG = {"hofzettel_holen": 1, "frachtbrief": 2, "hofzettel": 3, "hand": 9}
GELB_MIN = 180     # ab 3 Std. Abweichung zum Soll: genauer hinsehen
ROT_MIN = 12 * 60  # ab 12 Std.: fast sicher falsch gelesen oder falsche Tour


@dataclass
class ImportErgebnis:
    belege: int = 0
    vorschlaege: int = 0
    ohne_zuordnung: int = 0
    fehler: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ Hilfen
def norm_auftrag(v: str | None) -> str:
    """'L 5047-400' und '5047-400' sollen zusammenpassen: nur Ziffern und Bindestrich vergleichen."""
    return re.sub(r"[^0-9-]", "", v or "")


def _zeit(v) -> datetime | None:
    if not v:
        return None
    v = str(v).strip()
    for fmt in ("%d.%m.%Y %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%d.%m.%y %H:%M"):
        try:
            return datetime.strptime(v, fmt)
        except ValueError:
            pass
    raise ValueError(f"Zeit nicht lesbar: {v}")


def _liste(v) -> list[str]:
    if not v:
        return []
    if isinstance(v, str):
        v = re.split(r"[;,/]", v)
    return [str(x).strip() for x in v if str(x).strip()]


def _fmt(d: datetime) -> str:
    return d.strftime("%d.%m.%Y %H:%M")


def _min(a: datetime, b: datetime) -> int:
    return round((a - b).total_seconds() / 60)


# ------------------------------------------------------------------ Zuordnung
def _passende_auftraege(db: Session, beleg: Beleg) -> list[Transportauftrag]:
    auftr = [norm_auftrag(a) for a in _liste(beleg.auftraege)]
    auftr = [a for a in auftr if len(a) >= 4]
    wabs = _liste(beleg.wabs)
    stmt = (select(Transportauftrag).join(Abschnitt).join(Tour)
            .options(selectinload(Transportauftrag.abschnitt).selectinload(Abschnitt.tour))
            .where(Transportauftrag.entfallen.is_(False)))
    if beleg.tour_nummer:
        stmt = stmt.where(Tour.nummer == beleg.tour_nummer)
    else:  # ohne Tournummer nur Touren rund um die Belegzeit
        t = beleg.ankunft or beleg.abfahrt
        if t is None:
            return []
        stmt = stmt.where(Tour.beginn.between(t - timedelta(days=3), t + timedelta(days=1)))
    kandidaten = db.scalars(stmt).all()
    treffer = [ta for ta in kandidaten if auftr and any(
        norm_auftrag(ta.nummer).endswith(a) or a.endswith(norm_auftrag(ta.nummer) or "#") for a in auftr)]
    if not treffer and wabs:
        treffer = [ta for ta in kandidaten if ta.wab and ta.wab in wabs]
    if not treffer and beleg.tour_nummer and not auftr and not wabs:
        treffer = kandidaten
    return treffer


def _ziel_abschnitte(beleg: Beleg, tas: list[Transportauftrag]) -> list[tuple[str, Abschnitt, datetime, str]]:
    """(Feld, Abschnitt, Zeit, Quelle) für jede Zeit auf dem Beleg."""
    abschnitte = sorted({ta.abschnitt.id: ta.abschnitt for ta in tas}.values(), key=lambda a: (a.tour_id, a.nr))
    if not abschnitte:
        return []
    ziele = []
    if beleg.art == "frachtbrief":
        if beleg.abfahrt:
            ziele.append(("abfahrt_ist", abschnitte[0], beleg.abfahrt, "frachtbrief"))
        if beleg.ankunft:
            ziele.append(("ankunft_ist", abschnitte[-1], beleg.ankunft, "frachtbrief"))
    else:
        zeit = beleg.ankunft or beleg.abfahrt
        ort = (beleg.ort or "").lower()

        def am_ort(hp):
            return bool(ort and hp and any(ort in (x or "").lower() for x in (hp.ort, hp.name, hp.kurzname)))

        if beleg.aktion == "bringen":
            a = next((a for a in abschnitte if am_ort(a.nach)), abschnitte[-1])
            ziele.append(("ankunft_ist", a, zeit, "hofzettel"))
        elif beleg.aktion == "holen":
            a = next((a for a in abschnitte if am_ort(a.von)), abschnitte[0])
            ziele.append(("abfahrt_ist", a, zeit, "hofzettel_holen"))
    return ziele


# ------------------------------------------------------------------ Prüfung
def pruefe(feld: str, a: Abschnitt, zeit: datetime, beleg: Beleg, quelle: str) -> tuple[datetime, str, list[str]]:
    """Gibt (ggf. korrigierte Zeit, Ampel, Hinweise) zurück."""
    hinweise, ampel = [], "gruen"
    soll = a.abfahrt_soll if feld == "abfahrt_ist" else a.ankunft_soll
    if soll:
        d = _min(zeit, soll)
        if abs(d) > ROT_MIN:  # Mitternacht: Datum auf dem Brief passt oft nicht zur Uhrzeit
            for tage in (1, -1):
                k = zeit + timedelta(days=tage)
                if abs(_min(k, soll)) <= GELB_MIN:
                    hinweise.append(f"Datum auf {k:%d.%m.} korrigiert (Fahrt über Mitternacht).")
                    zeit, d, ampel = k, _min(k, soll), "gelb"
                    break
        if abs(d) > ROT_MIN:
            hinweise.append(f"{d / 60:+.1f} Std. vom Soll ({_fmt(soll)}). Falsch gelesen oder falsche Tour?")
            ampel = "rot"
        elif abs(d) > GELB_MIN:
            hinweise.append(f"{d / 60:+.1f} Std. vom Soll ({_fmt(soll)}).")
            ampel = "gelb" if ampel == "gruen" else ampel
        elif abs(d) <= 2 and quelle == "frachtbrief":
            hinweise.append("Genau die Sollzeit. Evtl. hat der Fahrer nur das Soll abgeschrieben.")
            ampel = "gelb" if ampel == "gruen" else ampel
    if feld == "abfahrt_ist":
        gest = min((t.soll_gestellung for t in a.auftraege if t.soll_gestellung), default=None)
        if gest and zeit < gest:
            hinweise.append(f"Abfahrt vor der Gestellung ({_fmt(gest)}).")
            ampel = "rot"
        if a.ankunft_ist and zeit > a.ankunft_ist:
            hinweise.append("Abfahrt liegt nach der eingetragenen Ankunft.")
            ampel = "rot"
    if feld == "ankunft_ist" and a.abfahrt_ist and zeit < a.abfahrt_ist:
        hinweise.append("Ankunft liegt vor der eingetragenen Abfahrt.")
        ampel = "rot"
    if beleg.unsicher:
        hinweise.append(f"Beim Lesen unsicher: {beleg.unsicher}")
        ampel = "gelb" if ampel == "gruen" else ampel
    if quelle == "hofzettel_holen":
        hinweise.append("Abholzeit am Hof, die Abfahrt ist meist kurz danach.")
        ampel = "gelb" if ampel == "gruen" else ampel
    aktuell, aktuell_quelle = getattr(a, feld), getattr(a, f"{feld}_quelle")
    if aktuell and RANG.get(aktuell_quelle or "hand", 9) >= RANG[quelle] and aktuell != zeit:
        wer = "von Hand" if aktuell_quelle in (None, "hand") else f"aus {aktuell_quelle}"
        hinweise.append(f"Feld ist schon {wer} gefüllt ({_fmt(aktuell)}) und wird nicht überschrieben.")
        ampel = "rot"
    return zeit, ampel, hinweise


# ------------------------------------------------------------------ Import
def lies_datei(roh: bytes) -> list[dict]:
    daten = json.loads(roh.decode("utf-8-sig"))
    return daten["belege"] if isinstance(daten, dict) else daten


def importiere_belege(db: Session, roh: bytes, dateiname: str, benutzer: str | None) -> ImportErgebnis:
    erg = ImportErgebnis()
    for i, b in enumerate(lies_datei(roh), 1):
        try:
            art = (b.get("art") or "frachtbrief").lower().replace("-", "").replace(" ", "")
            art = "hofzettel" if art.startswith("hof") else "frachtbrief"
            zeit_hz = _zeit(b.get("zeit"))
            aktion = (b.get("aktion") or "").lower() or None
            beleg = Beleg(
                art=art, belegnummer=b.get("belegnummer"), foto=b.get("foto"), tour_nummer=b.get("tour"),
                auftraege="; ".join(_liste(b.get("auftraege"))) or None, wabs="; ".join(_liste(b.get("wabs"))) or None,
                ort=b.get("ort"), aktion=aktion, fahrer=b.get("fahrer"), kennzeichen=b.get("kennzeichen"),
                abfahrt=_zeit(b.get("abfahrt")) or (zeit_hz if aktion == "holen" else None),
                ankunft=_zeit(b.get("ankunft")) or (zeit_hz if aktion == "bringen" else None),
                unsicher=b.get("unsicher"), hochgeladen_von=benutzer, importdatei=dateiname)
        except (ValueError, TypeError) as e:
            erg.fehler.append(f"Beleg {i}: {e}")
            continue
        db.add(beleg)
        db.flush()
        erg.belege += 1
        tas = _passende_auftraege(db, beleg)
        ziele = _ziel_abschnitte(beleg, tas)
        if not ziele and tas and not (beleg.abfahrt or beleg.ankunft):
            pass  # Beleg ohne sichere Zeiten: nur WAB übernehmen
        elif not ziele:
            erg.ohne_zuordnung += 1
            db.add(Vorschlag(beleg=beleg, feld="abfahrt_ist" if beleg.abfahrt else "ankunft_ist",
                             wert=_fmt(beleg.ankunft or beleg.abfahrt) if (beleg.ankunft or beleg.abfahrt) else "",
                             ampel="rot", pruefung="Keine passende Tour bzw. kein passender Auftrag gefunden."))
            continue
        for feld, a, zeit, quelle in ziele:
            zeit, ampel, hinweise = pruefe(feld, a, zeit, beleg, quelle)
            db.add(Vorschlag(beleg=beleg, abschnitt=a, feld=feld, wert=_fmt(zeit), ampel=ampel,
                             pruefung="\n".join(hinweise) or None))
            erg.vorschlaege += 1
        # WAB: nur wenn Anzahl WABs und Aufträge zusammenpassen und das Feld leer ist
        wabs = _liste(beleg.wabs)
        offen = [ta for ta in tas if not ta.wab]
        if beleg.art == "frachtbrief" and wabs and len(wabs) == len(tas) and offen:
            for ta, wab in zip(sorted(tas, key=lambda t: t.nummer or ""), sorted(wabs)):
                if not ta.wab:
                    eindeutig = len(tas) == 1
                    db.add(Vorschlag(
                        beleg=beleg, abschnitt=ta.abschnitt, feld=f"wab:{ta.id}", wert=wab,
                        ampel="gruen" if eindeutig and not beleg.unsicher else "gelb",
                        pruefung=None if eindeutig else
                        f"WAB für Auftrag {ta.nummer}. Der Frachtbrief nennt {len(wabs)} WABs für {len(tas)} Aufträge, "
                        "die Zuordnung WAB ↔ Auftrag ist geraten. Bitte prüfen."))
                    erg.vorschlaege += 1
    db.commit()
    return erg


# ------------------------------------------------------------------ Übernehmen
def _quelle(v: Vorschlag) -> str:
    if v.beleg.art == "hofzettel":
        return "hofzettel" if v.beleg.aktion == "bringen" else "hofzettel_holen"
    return "frachtbrief"


def uebernehmen(db: Session, v: Vorschlag, benutzer: str | None) -> str | None:
    """Trägt den Vorschlag ein. Gibt einen Grund zurück, falls es nicht geht."""
    if v.status != "offen":
        return "schon bearbeitet"
    if v.abschnitt is None:
        return "keine Tour zugeordnet"
    jetzt = datetime.now()
    if v.feld.startswith("wab:"):
        ta = db.get(Transportauftrag, int(v.feld.split(":")[1]))
        if ta.wab and ta.wab != v.wert:
            return f"WAB ist schon gefüllt ({ta.wab})"
        setze(db, ta, "wab", v.wert, quelle=_quelle(v), benutzer=benutzer)
    else:
        a, quelle = v.abschnitt, _quelle(v)
        aktuell_quelle = getattr(a, f"{v.feld}_quelle")
        if getattr(a, v.feld) and RANG.get(aktuell_quelle or "hand", 9) >= RANG[quelle]:
            return "Feld ist schon gleichwertig oder von Hand gefüllt"
        setze(db, a, v.feld, _zeit(v.wert), quelle=quelle, benutzer=benutzer)
        # andere offene Vorschläge für dasselbe Feld sind damit erledigt
        for alt in db.scalars(select(Vorschlag).where(Vorschlag.abschnitt_id == a.id, Vorschlag.feld == v.feld,
                                                      Vorschlag.status == "offen", Vorschlag.id != v.id)):
            if RANG[_quelle(alt)] <= RANG[quelle]:
                alt.status, alt.bearbeitet_von, alt.bearbeitet_am = "ersetzt", benutzer, jetzt
    v.status, v.bearbeitet_von, v.bearbeitet_am = "uebernommen", benutzer, jetzt
    return None


def offene(db: Session):
    return db.scalars(select(Vorschlag).options(selectinload(Vorschlag.beleg),
                                                selectinload(Vorschlag.abschnitt).selectinload(Abschnitt.tour))
                      .where(Vorschlag.status == "offen").order_by(Vorschlag.id)).all()


def alle_gruenen_uebernehmen(db: Session, benutzer: str | None) -> tuple[int, int]:
    ok = nicht = 0
    # Hof-Zettel zuerst, damit sie bei Konflikten gewinnen
    gruene = sorted((v for v in offene(db) if v.ampel == "gruen"), key=lambda v: -RANG[_quelle(v)])
    for v in gruene:
        if v.status != "offen":
            continue
        if uebernehmen(db, v, benutzer) is None:
            ok += 1
        else:
            nicht += 1
    db.commit()
    return ok, nicht

