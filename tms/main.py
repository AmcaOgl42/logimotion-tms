"""Startpunkt: `python -m tms` startet den Server."""
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import __version__
from .core.models import Abschnitt, Importlauf, Tour
from .db import get_db
from .modules.datagate.routes import router as datagate_router
from .modules.frachtbriefe.routes import router as frachtbriefe_router
from .modules.touren.routes import router as touren_router
from .web import benutzer_von, templates

app = FastAPI(title="Logimotion TMS", version=__version__, docs_url="/api/docs", redoc_url=None)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.include_router(touren_router)
app.include_router(frachtbriefe_router)
app.include_router(datagate_router)


@app.middleware("http")
async def benutzer_pflicht(request: Request, call_next):
    """Ohne Namen geht es zuerst zur Anmeldung, damit das Protokoll weiß, wer was geändert hat."""
    frei = request.url.path.startswith(("/static", "/anmelden", "/api"))
    if not frei and not benutzer_von(request):
        return RedirectResponse("/anmelden", status_code=303)
    return await call_next(request)


@app.get("/anmelden", response_class=HTMLResponse)
def anmelden_seite(request: Request):
    return templates.TemplateResponse(request, "anmelden.html", {})


@app.post("/anmelden")
def anmelden(name: str = Form(...)):
    antwort = RedirectResponse("/", status_code=303)
    antwort.set_cookie("tms_benutzer", quote(name.strip()[:60]), max_age=60 * 60 * 24 * 365, samesite="lax")
    return antwort


@app.get("/abmelden")
def abmelden():
    antwort = RedirectResponse("/anmelden", status_code=303)
    antwort.delete_cookie("tms_benutzer")
    return antwort


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    jetzt = datetime.now()
    monatsanfang = jetzt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    touren_monat = db.scalar(select(func.count(Tour.id)).where(Tour.beginn >= monatsanfang)) or 0
    touren_gesamt = db.scalar(select(func.count(Tour.id))) or 0
    # Abschnitte, die schon vorbei sind, aber noch keine Ist-Zeiten haben
    offen = db.scalar(select(func.count(Abschnitt.id)).where(
        Abschnitt.entfallen.is_(False), Abschnitt.ankunft_soll < jetzt,
        (Abschnitt.abfahrt_ist.is_(None)) | (Abschnitt.ankunft_ist.is_(None)))) or 0
    letzter_import = db.scalar(select(Importlauf).order_by(Importlauf.id.desc()).limit(1))
    return templates.TemplateResponse(request, "dashboard.html", dict(
        touren_monat=touren_monat, touren_gesamt=touren_gesamt, offen=offen, letzter_import=letzter_import))


@app.get("/api/status")
def status():
    return {"ok": True, "version": __version__}
