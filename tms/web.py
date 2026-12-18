"""Gemeinsames für die Oberfläche: Vorlagen, Filter, angemeldeter Benutzer, Modulliste."""
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote

from fastapi import Request
from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.add_extension("jinja2.ext.do")

# Übersicht aller Module. Neue Module werden hier eingetragen und erscheinen im Menü und auf dem Dashboard.
MODULE = [
    {"name": "Touren", "pfad": "/touren", "status": "aktiv",
     "text": "Datagate-Fahrplan importieren, Touren ansehen, Ist-Zeiten pflegen."},
    {"name": "Frachtbriefe", "pfad": "/frachtbriefe", "status": "aktiv",
     "text": "Ausgelesene Frachtbriefe und Hof-Zettel prüfen und als Ist-Zeiten übernehmen."},
    {"name": "Datagate Ist-Daten", "pfad": None, "status": "geplant",
     "text": "Ist-Daten-Datei für Datagate automatisch ausfüllen (heute noch per Tourenplan-Programm)."},
    {"name": "Tankkontrolle", "pfad": None, "status": "geplant", "text": "Tankungen erfassen und prüfen."},
    {"name": "Palettenkonto", "pfad": None, "status": "geplant", "text": "Palettensalden pro Kunde und Standort."},
]


def benutzer_von(request: Request) -> str | None:
    v = request.cookies.get("tms_benutzer")
    return unquote(v) if v else None


def _dt(v, fmt="%d.%m.%Y %H:%M"):
    return v.strftime(fmt) if isinstance(v, datetime) else ""


def _dt_input(v):
    return v.strftime("%Y-%m-%dT%H:%M") if isinstance(v, datetime) else ""


def _euro(v):
    if v is None or v == "":
        return ""
    s = f"{Decimal(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} €"


def _zahl(v):
    return "" if v is None else f"{int(v):,}".replace(",", ".")


def _diff_min(ist, soll):
    if not (isinstance(ist, datetime) and isinstance(soll, datetime)):
        return None
    return round((ist - soll).total_seconds() / 60)


templates.env.filters.update(dt=_dt, dt_input=_dt_input, euro=_euro, zahl=_zahl)
templates.env.globals.update(MODULE=MODULE, diff_min=_diff_min, benutzer_von=benutzer_von)
