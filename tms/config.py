"""Einstellungen. Alles lässt sich über Umgebungsvariablen oder die Datei `tms.env` ändern."""
import os
from pathlib import Path

BASIS = Path(__file__).resolve().parent.parent


def _lade_env_datei():
    datei = BASIS / "tms.env"
    if not datei.exists():
        return
    for zeile in datei.read_text(encoding="utf-8").splitlines():
        zeile = zeile.strip()
        if zeile and not zeile.startswith("#") and "=" in zeile:
            k, v = zeile.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_lade_env_datei()

DATEN = Path(os.environ.get("TMS_DATEN", BASIS / "daten"))
DATEN.mkdir(parents=True, exist_ok=True)

# SQLite reicht für ein Büro mit mehreren PCs. Für mehr Nutzer später z. B.
# TMS_DATENBANK=postgresql+psycopg://tms:passwort@server/tms
DATENBANK_URL = os.environ.get("TMS_DATENBANK", f"sqlite:///{(DATEN / 'tms.db').as_posix()}")

# Ordner, aus dem XML-Exporte automatisch übernommen werden (Knopf "Ordner einlesen").
EXPORT_ORDNER = Path(os.environ.get("TMS_EXPORT_ORDNER", DATEN / "Exporte"))
EXPORT_ORDNER.mkdir(parents=True, exist_ok=True)

HOST = os.environ.get("TMS_HOST", "0.0.0.0")  # 0.0.0.0 = auch von anderen PCs erreichbar
PORT = int(os.environ.get("TMS_PORT", "8000"))
