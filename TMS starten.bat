@echo off
chcp 65001 >nul
title Logimotion TMS
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
  echo Python fehlt. Bitte von https://www.python.org/downloads/ installieren
  echo und dabei "Add python.exe to PATH" anhaken.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Erster Start: richte das TMS ein, das dauert etwa eine Minute ...
  py -3 -m venv .venv || goto fehler
)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto fehler

".venv\Scripts\python.exe" -m tms
pause
exit /b 0

:fehler
echo.
echo Einrichtung fehlgeschlagen. Bitte die Meldung oben an Claude schicken.
pause
exit /b 1
