import io
from datetime import datetime
from pathlib import Path

import xlrd
from sqlalchemy import select
from xlutils.copy import copy as xls_kopie

from tms.core.models import Tour
from tms.modules.datagate.ist_daten import fuelle
from tms.modules.touren.importer import importiere

VORLAGE = Path(__file__).parent / "daten" / "datagate_ist.xls"  # echte Datagate-Datei (Okt. 2026)


def _datagate_datei(zeilen):
    """Echte Datagate-Datei als Vorlage nehmen und die Datenzeilen ersetzen."""
    rb = xlrd.open_workbook(str(VORLAGE), formatting_info=True)
    wb = xls_kopie(rb)
    ws = wb.get_sheet(0)
    for i, (tour, ta, wab) in enumerate(zeilen):
        r = 8 + i
        ws.write(r, 0, tour)
        ws.write(r, 1, ta)
        ws.write(r, 6, "")
        ws.write(r, 7, "")
        ws.write(r, 8, wab)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def test_ist_daten_ausfuellen(db, fahrplan):
    importiere(db, fahrplan, "fahrplan.xml")
    tour = db.scalar(select(Tour).where(Tour.nummer == "20260921-3583"))
    a = tour.abschnitte[1]  # Auftrag 152466124
    a.abfahrt_ist, a.ankunft_ist = datetime(2026, 9, 21, 22, 35), datetime(2026, 9, 22, 3, 5)
    a.auftraege[0].wab = "614234"
    db.commit()

    erg = fuelle(db, _datagate_datei([("20260921-3583", "152466124", ""), ("20260101-0001", "1", "")]), "ist.xls")
    assert erg.fehler is None
    bekannt, unbekannt = erg.zeilen
    assert bekannt.status == "gefuellt" and bekannt.gefuellt == ["Ist-Abfahrt", "Ist-Ankunft", "WAB-Nr"]
    assert unbekannt.status == "unbekannt"

    sh = xlrd.open_workbook(file_contents=erg.inhalt).sheet_by_index(0)
    assert sh.cell_value(0, 9) == "LMBobFgoDffoE6ezjcTH3fXrA+A="  # Kennung bleibt
    assert xlrd.xldate_as_datetime(sh.cell_value(8, 6), 0) == datetime(2026, 9, 21, 22, 35)
    assert xlrd.xldate_as_datetime(sh.cell_value(8, 7), 0) == datetime(2026, 9, 22, 3, 5)
    assert sh.cell_value(8, 8) == "614234"


def test_vorhandene_werte_bleiben(db, fahrplan):
    importiere(db, fahrplan, "fahrplan.xml")
    tour = db.scalar(select(Tour).where(Tour.nummer == "20260921-3583"))
    tour.abschnitte[1].auftraege[0].wab = "614234"
    db.commit()
    erg = fuelle(db, _datagate_datei([("20260921-3583", "152466124", "999999")]), "ist.xls")
    z = erg.zeilen[0]
    assert "WAB-Nr" not in z.gefuellt and any("WAB-Nr" in h for h in z.hinweise)
    assert z.fehlt == ["Ist-Abfahrt", "Ist-Ankunft"]
    sh = xlrd.open_workbook(file_contents=erg.inhalt).sheet_by_index(0)
    assert sh.cell_value(8, 8) == "999999"


def test_falsche_datei(db):
    assert fuelle(db, b"kein excel", "x.xls").fehler


def test_seite(client):
    assert client.get("/datagate").status_code == 200
    r = client.post("/datagate", files={"datei": ("ist.xls", VORLAGE.read_bytes(), "application/vnd.ms-excel")})
    assert r.status_code == 200 and "nicht im TMS" in r.text
