import json
from datetime import datetime

from sqlalchemy import select

from tms.core.models import Tour
from tms.modules.frachtbriefe.auswertung import alle_gruenen_uebernehmen, importiere_belege, offene, uebernehmen
from tms.modules.frachtbriefe.models import Vorschlag
from tms.modules.touren.importer import importiere

TOUR = "20260921-3583"  # Abschnitt 2: Rheinberg -> Saulheim, Auftrag T 4455-213, Soll 21.09. 22:20 / 22.09. 03:00


def _belege(*b):
    return json.dumps({"belege": list(b)}).encode()


def _abschnitt2(db):
    db.expire_all()
    return db.scalar(select(Tour).where(Tour.nummer == TOUR)).abschnitte[1]


def _aufraeumen(db):
    for v in db.scalars(select(Vorschlag)).all():
        db.delete(v.beleg)
    t = db.scalar(select(Tour).where(Tour.nummer == TOUR))
    if t:
        for a in t.abschnitte:
            a.abfahrt_ist = a.ankunft_ist = a.abfahrt_ist_quelle = a.ankunft_ist_quelle = None
            for ta in a.auftraege:
                ta.wab = None
    db.commit()


def test_frachtbrief_und_hofzettel(db, fahrplan):
    importiere(db, fahrplan, "fahrplan.xml")
    _aufraeumen(db)
    erg = importiere_belege(db, _belege(
        {"art": "frachtbrief", "belegnummer": "033890001", "tour": TOUR, "auftraege": ["4455-213"],
         "wabs": ["614234"], "abfahrt": "21.09.2026 22:35", "ankunft": "21.09.2026 03:10"},
        {"art": "hofzettel", "ort": "Saulheim", "aktion": "bringen", "zeit": "22.09.2026 03:05",
         "wabs": ["614234"], "auftraege": ["T 4455-213"]},
    ), "belege.json", "Test")
    assert erg.belege == 2 and erg.ohne_zuordnung == 0
    vs = {(v.beleg.art, v.feld): v for v in offene(db)}
    an_fb = vs[("frachtbrief", "ankunft_ist")]
    assert an_fb.wert == "22.09.2026 03:10" and an_fb.ampel == "gelb" and "Mitternacht" in an_fb.pruefung
    assert vs[("frachtbrief", "abfahrt_ist")].ampel == "gruen"
    assert vs[("hofzettel", "ankunft_ist")].ampel == "gruen"

    ok, nicht = alle_gruenen_uebernehmen(db, "Test")
    assert ok == 3 and nicht == 0  # Abfahrt, Ankunft (Hof-Zettel), WAB
    a = _abschnitt2(db)
    assert a.abfahrt_ist == datetime(2026, 9, 21, 22, 35) and a.abfahrt_ist_quelle == "frachtbrief"
    assert a.ankunft_ist == datetime(2026, 9, 22, 3, 5) and a.ankunft_ist_quelle == "hofzettel"
    # die handschriftliche Ankunft ist durch den Hof-Zettel erledigt
    assert db.get(Vorschlag, an_fb.id).status == "ersetzt"


def test_hand_wird_nie_ueberschrieben(db, fahrplan):
    importiere(db, fahrplan, "fahrplan.xml")
    _aufraeumen(db)
    a = _abschnitt2(db)
    a.ankunft_ist, a.ankunft_ist_quelle = datetime(2026, 9, 22, 3, 30), "hand"
    db.commit()
    importiere_belege(db, _belege({"art": "hofzettel", "ort": "Saulheim", "aktion": "bringen",
                                   "zeit": "22.09.2026 03:05", "auftraege": ["T 4455-213"], "tour": TOUR}), "b.json", "T")
    v = next(v for v in offene(db) if v.feld == "ankunft_ist")
    assert v.ampel == "rot" and "nicht überschrieben" in v.pruefung
    assert uebernehmen(db, v, "T") is not None
    db.rollback()
    assert _abschnitt2(db).ankunft_ist == datetime(2026, 9, 22, 3, 30)


def test_unbekannter_auftrag_und_unplausible_zeit(db, fahrplan):
    importiere(db, fahrplan, "fahrplan.xml")
    _aufraeumen(db)
    erg = importiere_belege(db, _belege(
        {"art": "frachtbrief", "auftraege": ["9999-999"], "abfahrt": "21.09.2026 22:00"},
        {"art": "frachtbrief", "tour": TOUR, "auftraege": ["4455-213"], "abfahrt": "23.09.2026 15:00",
         "unsicher": "Stunde schwer lesbar"},
    ), "b.json", "T")
    assert erg.ohne_zuordnung == 1
    rot = [v for v in offene(db) if v.ampel == "rot"]
    assert len(rot) == 2
    assert any("Falsch gelesen" in (v.pruefung or "") and "schwer lesbar" in v.pruefung for v in rot)


def test_seite(client, db, fahrplan):
    importiere(db, fahrplan, "fahrplan.xml")
    _aufraeumen(db)
    r = client.post("/frachtbriefe/import", files={"datei": ("b.json", _belege(
        {"art": "frachtbrief", "tour": TOUR, "auftraege": ["4455-213"], "abfahrt": "21.09.2026 22:35"}), "application/json")})
    assert r.status_code == 200 and "1 Belege eingelesen" in r.text
    v = offene(db)[0]
    r = client.post(f"/frachtbriefe/vorschlag/{v.id}/uebernehmen")
    assert r.status_code == 200
    assert _abschnitt2(db).abfahrt_ist == datetime(2026, 9, 21, 22, 35)
    assert client.get(f"/frachtbriefe/beleg/{v.beleg_id}").status_code == 200
    assert client.get(f"/touren/{_abschnitt2(db).tour_id}").status_code == 200
