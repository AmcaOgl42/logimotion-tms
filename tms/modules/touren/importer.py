"""Datagate-Fahrplan (XML) in die Datenbank übernehmen.

Regeln:
- Eine Tour wird über ihre Nummer erkannt, ein Abschnitt über seine Position, ein Auftrag über die TA-ID.
- Ein älterer Export überschreibt nie einen neueren.
- Handeinträge (Ist-Zeiten, WAB, CCC, Fahrer, Anhänger, Bemerkungen) werden nie überschrieben.
- Verschwindet ein Abschnitt/Auftrag aus dem Export, wird er gelöscht. Hat er schon Ist-Daten,
  bleibt er stehen und wird als "entfallen" markiert.
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.models import Abschnitt, Halteplatz, Importlauf, Tour, Transportauftrag

# Datagate liefert Umlaute manchmal schon kaputt (Ersatzzeichen). Bekannte Fälle reparieren.
REPARATUR = {
    "STRA\ufffdE": "STRASSE", "Stra\ufffde": "Straße", "\ufffdBER": "ÜBER", "\ufffdber": "über",
    "HERB\ufffdCKER": "HERBÄCKER", "S\ufffdRGENLOCHER": "SÖRGENLOCHER", "Drittgesch\ufffdft": "Drittgeschäft",
    "M\ufffdNCHENGLADBACH": "MÖNCHENGLADBACH", "M\ufffdnchengladbach": "Mönchengladbach",
    "Umz\ufffdge": "Umzüge", "ZALM\ufffdN": "ZALMÖN",
}


@dataclass
class Ergebnis:
    dateiname: str
    exportstand: datetime | None = None
    neu: int = 0
    aktualisiert: int = 0
    uebersprungen: int = 0
    hinweise: list[str] = field(default_factory=list)


def _decode(roh: bytes) -> str:
    try:
        text = roh.decode("utf-8")
    except UnicodeDecodeError:
        text = roh.decode("cp1252", errors="replace")
    for alt, neu in REPARATUR.items():
        text = text.replace(alt, neu)
    if text.lstrip().startswith("<?xml"):
        text = text[text.find("?>") + 2:]
    return text


def _t(el, pfad):
    if el is None:
        return None
    x = el.find(pfad)
    return x.text.strip() if x is not None and x.text and x.text.strip() else None


def _zeit(el, pfad):
    v = _t(el, pfad)
    if not v:
        return None
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S"):
        try:
            return datetime.strptime(v, fmt)
        except ValueError:
            pass
    return None


def _dez(el, pfad):
    v = _t(el, pfad)
    try:
        return Decimal(v) if v else None
    except InvalidOperation:
        return None


def _int(el, pfad):
    v = _dez(el, pfad)
    return int(v) if v is not None else None


def _setze_xml(obj, werte: dict) -> bool:
    geaendert = False
    for k, v in werte.items():
        if getattr(obj, k) != v:
            setattr(obj, k, v)
            geaendert = True
    return geaendert


def _halteplaetze(db: Session, root) -> dict[str, Halteplatz]:
    result = {}
    for h in root.iter("halteplatz"):
        ext = _t(h, "id")
        if not ext or ext in result:
            continue
        hp = db.scalar(select(Halteplatz).where(Halteplatz.extern_id == ext))
        if hp is None:
            hp = Halteplatz(extern_id=ext)
            db.add(hp)
        _setze_xml(hp, {k.replace("-", "_"): _t(h, k) for k in
                        ("kurzname", "name", "strasse", "hausnummer", "plz", "ort", "lkz", "bemerkung")})
        result[ext] = hp
    db.flush()
    return result


def _hp_ref(hp: dict, ende, db: Session):
    ext = _t(ende, "hp-id-ref") or _t(ende, "halteplatz/id")
    if not ext:
        return None
    if ext not in hp:  # Verweis auf einen Halteplatz aus einem früheren Export
        hp[ext] = db.scalar(select(Halteplatz).where(Halteplatz.extern_id == ext))
    return hp[ext]


def _hat_ist(a: Abschnitt) -> bool:
    return bool(a.abfahrt_ist or a.ankunft_ist or any(_ta_hat_hand(t) for t in a.auftraege))


def _ta_hat_hand(t: Transportauftrag) -> bool:
    return bool(t.wab or t.ccc or t.bemerkung)


def importiere(db: Session, roh: bytes, dateiname: str, benutzer: str | None = None) -> Ergebnis:
    erg = Ergebnis(dateiname)
    root = ET.fromstring(_decode(roh))
    erg.exportstand = _zeit(root, "aktuelles-datum")
    hp = _halteplaetze(db, root)

    for xt in root.findall("tour"):
        nr = _t(xt, "nummer")
        strecken = xt.findall("tourstrecken/tourstrecke")
        if not nr or not strecken:
            continue
        tour = db.scalar(select(Tour).where(Tour.nummer == nr))
        if tour is not None and tour.exportstand and erg.exportstand and erg.exportstand < tour.exportstand:
            erg.uebersprungen += 1
            erg.hinweise.append(f"Tour {nr}: in der Datenbank ist schon ein neuerer Stand.")
            continue
        ist_neu = tour is None
        if ist_neu:
            tour = Tour(nummer=nr)
            db.add(tour)

        gesamt_km = _int(xt, "entfernungen/gesamt-km")
        if gesamt_km is None:
            gesamt_km = sum(_int(s, "entfernungen/km") or 0 for s in strecken)
        geaendert = _setze_xml(tour, {
            "tourtyp": _t(xt, "tourtyp"), "tourstatus": _t(xt, "tourstatus"),
            "wfms_status": _t(xt, "wfms-tour-status"), "sl_kurzname": _t(xt, "sl-kurzname"),
            "id_karte": _t(xt, "id-karte"), "flottennummer": _t(xt, "flottennummer"),
            "kennzeichen": _t(xt, "kfz-kennzeichen"), "mobilfunk": _t(xt, "mobilfunknummer"),
            "fzg_typ": _t(xt, "fzg-typ"), "operations_bemerkung": _t(xt, "operations-bemerkung"),
            "gefahrgut": _t(xt, "gefahrgut_ind") == "J",
            "festpreis": _dez(xt, "bepreisung/festpreis"), "tarifpreis": _dez(xt, "bepreisung/tarifpreis"),
            "mautpreis": _dez(xt, "bepreisung/mautpreis"), "gesamt_km": gesamt_km,
            "beginn": _zeit(strecken[0], "planzeiten/ladebeginn"),
        })
        tour.exportstand = erg.exportstand or tour.exportstand
        db.flush()

        alte = {a.nr: a for a in tour.abschnitte}
        for i, s in enumerate(strecken, 1):
            a = alte.pop(i, None)
            if a is None:
                a = Abschnitt(nr=i)
                tour.abschnitte.append(a)
            von, nach = _hp_ref(hp, s.find("afz"), db), _hp_ref(hp, s.find("efz"), db)
            geaendert |= _setze_xml(a, {
                "von_id": von.id if von else None, "nach_id": nach.id if nach else None,
                "ladebeginn": _zeit(s, "planzeiten/ladebeginn"), "abfahrt_soll": _zeit(s, "planzeiten/abfahrt"),
                "ankunft_soll": _zeit(s, "planzeiten/ankunft"), "entladeende_soll": _zeit(s, "planzeiten/entladeende"),
                "km": _int(s, "entfernungen/km"), "fahrzeit_min": _int(s, "fahrzeit"), "entfallen": False,
            })
            db.flush()
            alte_ta = {t.ta_id: t for t in a.auftraege}
            for xta in s.findall("transport-auftraege/ta"):
                ta_id = _t(xta, "ta-id")
                if not ta_id:
                    continue
                t = alte_ta.pop(ta_id, None)
                if t is None:
                    t = Transportauftrag(ta_id=ta_id)
                    a.auftraege.append(t)
                geaendert |= _setze_xml(t, {
                    "nummer": _t(xta, "nummer"), "frachtbrief": _t(xta, "frachtbrief"),
                    "kunde": _t(xta, "kunde/kurzname"), "cont_typ": _t(xta, "cont-typ"),
                    "soll_gestellung": _zeit(xta, "soll-gestellung"), "soll_abzug": _zeit(xta, "soll-abzug"),
                    "kdb_nr": _t(xta, "kunden-auftraege/ka/kunden-auftrags-nummer"),
                    "gewicht_kg": _dez(xta, "kunden-auftraege/ka/container/gesamt-gewicht"), "entfallen": False,
                })
            for t in alte_ta.values():
                geaendert = True
                if _ta_hat_hand(t):
                    t.entfallen = True
                    erg.hinweise.append(f"Tour {nr}: Auftrag {t.nummer or t.ta_id} fehlt im Export, hat aber Handeinträge. Als entfallen markiert.")
                else:
                    a.auftraege.remove(t)
        for a in alte.values():
            geaendert = True
            if _hat_ist(a):
                a.entfallen = True
                erg.hinweise.append(f"Tour {nr}: Abschnitt {a.nr} fehlt im Export, hat aber Ist-Daten. Als entfallen markiert.")
            else:
                tour.abschnitte.remove(a)
        db.flush()
        if ist_neu:
            erg.neu += 1
        elif geaendert:
            erg.aktualisiert += 1

    db.add(Importlauf(benutzer=benutzer, dateiname=dateiname, exportstand=erg.exportstand, neu=erg.neu,
                      aktualisiert=erg.aktualisiert, uebersprungen=erg.uebersprungen,
                      hinweise="\n".join(erg.hinweise) or None))
    db.commit()
    return erg
