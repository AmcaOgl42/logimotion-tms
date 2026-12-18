#!/bin/bash
# Logimotion TMS auf dem Mac starten (Doppelklick).
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
  echo "Python 3.10 oder neuer fehlt."
  echo "Bitte von https://www.python.org/downloads/ installieren und danach erneut starten."
  read -r -p "Enter zum Schließen ..."
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "Erster Start: richte das TMS ein, das dauert etwa eine Minute ..."
  python3 -m venv .venv || { read -r -p "Einrichtung fehlgeschlagen. Enter zum Schließen ..."; exit 1; }
fi
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt \
  || { read -r -p "Einrichtung fehlgeschlagen. Bitte die Meldung an Claude schicken. Enter ..."; exit 1; }

( sleep 3; open "http://localhost:${TMS_PORT:-8000}" ) &
.venv/bin/python -m tms
