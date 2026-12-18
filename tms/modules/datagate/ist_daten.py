"""Datagate-Datei "Liste offener IstDaten" ausfüllen.

- Nur leere Felder werden gefüllt. Was in Datagate schon steht, bleibt und wird bei Abweichung gemeldet.
- Format und Kennung der Datei bleiben unverändert (altes Excel-Format .xls, Zellformate werden übernommen).
- Ein Auftrag über mehrere Abschnitte: Abfahrt aus dem ersten, Ankunft aus dem letzten Abschnitt.
"""
import io
from dataclasses import dataclass, field
from datetime import datetime

import xlrd
import xlwt
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from xlutils.copy import copy as xls_kopie

from ...core.models import Abschnitt, Tour, Transportauftrag

PFLICHT = ("Tournummer", "TA-ID", "Ist-Abfahrt", "Ist-Ankunft", "WAB-Nr")


@dataclass
class Zeile:
    tour: str
    ta_id: str
    tour_id: int | None = None
    status: str = ""  # gefuellt | teilweise | offen | unbekannt | vorhanden
    gefuellt: list[str] = field(default_factory=list)
    fehlt: list[str] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)


@dataclass
class Ergebnis:
    dateiname: str
    inhalt: bytes | None = None
    zeilen: list[Zeile] = field(default_factory=list)
    fehler: str | None = None

    @property
    def anzahl_gefuellt(self):
        return sum(len(z.gefuellt) for z in self.zeilen)


def _text(v) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip() if v is not None else ""


def ist_werte(db: Session) -> dict[tuple[str, str], dict]:
    """{(Tournummer, TA-ID): {Ist-Abfahrt, Ist-Ankunft, WAB-Nr, tour_id}} aus der Datenbank."""
    zeilen: dict[tuple[str, str], list] = {}
    stmt = (select(Transportauftrag, Abschnitt, Tour).join(Abschnitt, Transportauftrag.abschnitt_id == Abschnitt.id)
            .join(Tour, Abschnitt.tour_id == Tour.id).where(Transportauftrag.entfallen.is_(False)))
    for ta, a, t in db.execute(stmt):
        zeilen.setdefault((t.nummer, ta.ta_id), []).append((a.nr, a, ta, t))
    werte = {}
    for key, liste in zeilen.items():
        liste.sort(key=lambda x: x[0])
        werte[key] = {"Ist-Abfahrt": liste[0][1].abfahrt_ist, "Ist-Ankunft": liste[-1][1].ankunft_ist,
                      "WAB-Nr": next((x[2].wab for x in liste if x[2].wab), None), "tour_id": liste[0][3].id}
    return werte


def fuelle(db: Session, roh: bytes, dateiname: str) -> Ergebnis:
    erg = Ergebnis(dateiname)
    try:
        rb = xlrd.open_workbook(file_contents=roh, formatting_info=True)
    except Exception as e:  # noqa: BLE001
        erg.fehler = f"Datei nicht lesbar ({e}). Bitte die .xls direkt aus Datagate nehmen."
        return erg
    sh = rb.sheet_by_index(0)
    kopf = next((r for r in range(sh.nrows) if _text(sh.cell_value(r, 0)) == "Tournummer"), None)
    if kopf is None:
        erg.fehler = "Keine Spalte 'Tournummer' gefunden. Ist das die Datei 'Liste offener IstDaten'?"
        return erg
    spalte = {_text(sh.cell_value(kopf, c)): c for c in range(sh.ncols)}
    fehlt = [n for n in PFLICHT if n not in spalte]
    if fehlt:
        erg.fehler = f"Spalten fehlen: {', '.join(fehlt)}"
        return erg

    werte = ist_werte(db)
    wb = xls_kopie(rb)
    ws = wb.get_sheet(0)
    datum_stil = xlwt.easyxf(num_format_str="DD.MM.YYYY HH:MM")

    def schreibe(r, c, wert, stil=None):
        """Wert schreiben, vorhandenes Zellformat der Datagate-Datei behalten."""
        row = ws._Worksheet__rows.get(r)  # noqa: SLF001 - xlwt bietet dafür keine öffentliche Schnittstelle
        xf = row._Row__cells[c].xf_idx if row is not None and c in row._Row__cells else None  # noqa: SLF001
        if xf is None and stil is not None:
            ws.write(r, c, wert, stil)
        else:
            ws.write(r, c, wert)
            if xf is not None:
                ws._Worksheet__rows[r]._Row__cells[c].xf_idx = xf  # noqa: SLF001

    for r in range(kopf + 1, sh.nrows):
        nr, ta = _text(sh.cell_value(r, spalte["Tournummer"])), _text(sh.cell_value(r, spalte["TA-ID"]))
        if not nr:
            continue
        z = Zeile(nr, ta)
        erg.zeilen.append(z)
        unsere = werte.get((nr, ta))
        if unsere is None:
            z.status = "unbekannt"
            z.hinweise.append("Tour/Auftrag nicht im TMS. Fahrplan-XML schon importiert?")
            continue
        z.tour_id = unsere["tour_id"]
        for feld in ("Ist-Abfahrt", "Ist-Ankunft", "WAB-Nr"):
            c, neu, vorhanden = spalte[feld], unsere[feld], sh.cell_value(r, spalte[feld])
            if _text(vorhanden):
                if neu is not None:
                    if feld == "WAB-Nr":
                        gleich = _text(vorhanden) == _text(neu)
                    else:
                        alt = xlrd.xldate_as_datetime(vorhanden, rb.datemode) if isinstance(vorhanden, float) else None
                        gleich = alt is not None and abs((alt - neu).total_seconds()) < 60
                    if not gleich:
                        z.hinweise.append(f"{feld}: in Datagate steht etwas anderes als im TMS (bleibt wie in Datagate).")
                continue
            if neu is None:
                z.fehlt.append(feld)
                continue
            if isinstance(neu, datetime):
                schreibe(r, c, neu, datum_stil)
            else:
                schreibe(r, c, _text(neu))
            z.gefuellt.append(feld)
        z.status = ("offen" if not z.gefuellt and z.fehlt else "teilweise" if z.fehlt
                    else "gefuellt" if z.gefuellt else "vorhanden")
    puffer = io.BytesIO()
    wb.save(puffer)
    erg.inhalt = puffer.getvalue()
    return erg
