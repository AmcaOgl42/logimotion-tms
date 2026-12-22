"""Werte setzen und dabei die Änderung protokollieren."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from .models import Abschnitt, Aenderung, Tour, Transportauftrag

_OBJEKT = {Tour: "tour", Abschnitt: "abschnitt", Transportauftrag: "transportauftrag"}


def _objekt(obj) -> str:
    return _OBJEKT.get(type(obj), type(obj).__tablename__)


def _text(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.strftime("%d.%m.%Y %H:%M")
    if isinstance(v, date):
        return v.strftime("%d.%m.%Y")
    if isinstance(v, bool):
        return "ja" if v else "nein"
    if isinstance(v, Decimal):
        return f"{v:.2f}"
    return str(v)


def _tour_id(obj):
    if isinstance(obj, Tour):
        return obj.id
    if isinstance(obj, Abschnitt):
        return obj.tour_id
    if isinstance(obj, Transportauftrag):
        return obj.abschnitt.tour_id
    return None


def setze(db: Session, obj, feld: str, wert, *, quelle: str, benutzer: str | None,
          anzeige=None) -> bool:
    """Setzt obj.feld = wert. Gibt True zurück, wenn sich etwas geändert hat.
    `anzeige` macht aus dem Wert den Text fürs Protokoll, z. B. aus einer id den Namen."""
    alt = getattr(obj, feld)
    if _text(alt) == _text(wert):
        return False
    setattr(obj, feld, wert)
    if hasattr(obj, f"{feld}_quelle"):
        setattr(obj, f"{feld}_quelle", quelle if wert is not None else None)
    zeige = anzeige or _text
    db.add(Aenderung(benutzer=benutzer, quelle=quelle, objekt=_objekt(obj), objekt_id=obj.id,
                     tour_id=_tour_id(obj), feld=feld, alt=zeige(alt), neu=zeige(wert)))
    return True


def vermerke(db: Session, obj, ereignis: str, *, benutzer: str | None, quelle: str = "hand",
             alt: str | None = None, neu: str | None = None):
    """Protokolliert Anlegen, Löschen und Ähnliches. obj muss schon eine id haben (db.flush())."""
    db.add(Aenderung(benutzer=benutzer, quelle=quelle, objekt=_objekt(obj), objekt_id=obj.id,
                     tour_id=_tour_id(obj), feld=ereignis, alt=alt, neu=neu))
