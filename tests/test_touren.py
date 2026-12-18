from datetime import datetime

from sqlalchemy import select

from tms.core.models import Abschnitt, Aenderung, Tour
from tms.modules.touren.importer import importiere


def test_import_und_erneuter_import_behaelt_handeintraege(db, fahrplan):
    erg = importiere(db, fahrplan, "fahrplan.xml", "Test")
    assert erg.neu + erg.aktualisiert == 5
    tour = db.scalar(select(Tour).where(Tour.nummer == "20260921-3583"))
    assert tour.id_karte == "45777" and tour.gesamt_km == 543
    assert tour.abschnitte[0].von.strasse == "HERBÄCKER (IM BIRKENGRUND)"
    assert tour.abschnitte[1].auftraege[0].nummer == "T 4455-213"
    assert float(tour.preis) == 771.06 + 182.7

    a = tour.abschnitte[0]
    a.abfahrt_ist = datetime(2026, 9, 21, 17, 40)
    tour.abschnitte[1].auftraege[0].wab = "614234"
    tour.fahrer_name = "Stan Gelu"
    db.commit()

    erg2 = importiere(db, fahrplan, "fahrplan.xml", "Test")
    assert erg2.neu == 0 and erg2.aktualisiert == 0
    db.expire_all()
    tour = db.scalar(select(Tour).where(Tour.nummer == "20260921-3583"))
    assert tour.abschnitte[0].abfahrt_ist == datetime(2026, 9, 21, 17, 40)
    assert tour.abschnitte[1].auftraege[0].wab == "614234"
    assert tour.fahrer_name == "Stan Gelu"


def test_aelterer_export_wird_uebersprungen(db, fahrplan):
    importiere(db, fahrplan, "fahrplan.xml")
    alt = fahrplan.replace(b"01.10.2026 17:20", b"01.09.2026 08:00")
    erg = importiere(db, alt, "alt.xml")
    assert erg.uebersprungen == 5


def test_entfallener_abschnitt_mit_ist_bleibt(db, fahrplan):
    importiere(db, fahrplan, "fahrplan.xml")
    tour = db.scalar(select(Tour).where(Tour.nummer == "20260921-3583"))
    letzter = tour.abschnitte[-1]
    letzter.ankunft_ist = datetime(2026, 9, 22, 5, 0)
    n = len(tour.abschnitte)
    db.commit()
    # letzten Abschnitt dieser Tour aus der XML entfernen, neuerer Stand
    text = fahrplan.decode("cp1252")
    start = text.index("<nummer>20260921-3583</nummer>")
    ende = text.index("</tourstrecken>", start)
    letzte_strecke = text.rindex("<tourstrecke>", start, ende)
    text = text[:letzte_strecke] + text[ende:]
    text = text.replace("01.10.2026 17:20", "02.10.2026 08:00")
    erg = importiere(db, text.encode("cp1252"), "neu.xml")
    db.expire_all()
    tour = db.scalar(select(Tour).where(Tour.nummer == "20260921-3583"))
    assert len(tour.abschnitte) == n
    assert tour.abschnitte[-1].entfallen
    assert any("als entfallen" in h.lower() for h in erg.hinweise)


def test_oberflaeche(client, fahrplan, db):
    assert client.get("/", follow_redirects=False).status_code == 200
    r = client.post("/import", files=[("dateien", ("fahrplan.xml", fahrplan, "text/xml"))])
    assert r.status_code == 200 and "Stand 01.10.2026" in r.text
    r = client.get("/touren?monat=2026-09")
    assert "20260921-3583" in r.text
    tour = db.scalar(select(Tour).where(Tour.nummer == "20260921-3583"))
    assert client.get(f"/touren/{tour.id}").status_code == 200
    a = tour.abschnitte[0]
    r = client.post(f"/abschnitt/{a.id}", data={"abfahrt_ist": "2026-09-21T17:45", "ankunft_ist": ""})
    assert r.status_code == 200
    db.expire_all()
    a = db.get(Abschnitt, a.id)
    assert a.abfahrt_ist == datetime(2026, 9, 21, 17, 45) and a.abfahrt_ist_quelle == "hand"
    log = db.scalars(select(Aenderung).where(Aenderung.objekt_id == a.id, Aenderung.feld == "abfahrt_ist")).all()
    assert log[-1].benutzer == "Test" and log[-1].neu == "21.09.2026 17:45"
    assert client.get("/protokoll").status_code == 200
    assert client.get("/import").status_code == 200


def test_ohne_name_zur_anmeldung():
    from fastapi.testclient import TestClient
    from tms.main import app
    r = TestClient(app).get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/anmelden"
