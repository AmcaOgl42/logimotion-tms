import base64

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from ...db import get_db
from ...web import templates
from .ist_daten import fuelle

router = APIRouter(prefix="/datagate")


@router.get("", response_class=HTMLResponse)
def seite(request: Request):
    return templates.TemplateResponse(request, "datagate.html", dict(erg=None, download=None))


@router.post("", response_class=HTMLResponse)
async def ausfuellen(request: Request, datei: UploadFile = File(...), db: Session = Depends(get_db)):
    erg = fuelle(db, await datei.read(), datei.filename or "IstDaten.xls")
    download = base64.b64encode(erg.inhalt).decode() if erg.inhalt else None
    return templates.TemplateResponse(request, "datagate.html", dict(erg=erg, download=download))
