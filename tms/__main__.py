"""`python -m tms` – Datenbank auf den neuesten Stand bringen und Server starten."""
import socket
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config

from .config import BASIS, DATENBANK_URL, HOST, PORT


def datenbank_aktualisieren():
    cfg = Config(str(BASIS / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASIS / "migrations"))
    cfg.set_main_option("sqlalchemy.url", DATENBANK_URL)
    command.upgrade(cfg, "head")


def main():
    datenbank_aktualisieren()
    name = socket.gethostname()
    print()
    print("  Logimotion TMS läuft.")
    print(f"  Auf diesem PC:      http://localhost:{PORT}")
    print(f"  Von anderen PCs:    http://{name}:{PORT}")
    print("  Fenster offen lassen. Beenden mit Strg+C.")
    print()
    uvicorn.run("tms.main:app", host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
