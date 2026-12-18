# Logimotion TMS

Eigenes Transport-Management-System. Läuft auf einem PC im Büro, alle anderen PCs öffnen es im Browser.

## Starten (Hauptrechner)

1. Python installieren (python.org, bei der Installation „Add python.exe to PATH“ anhaken).
2. Diesen Ordner an einen festen Platz legen, z. B. `C:\TMS`.
3. `TMS starten.bat` doppelklicken. Beim ersten Start fragt Windows nach der Firewall:
   **„Private Netzwerke“ erlauben**, sonst kommen die anderen PCs nicht drauf.
4. Das Fenster zeigt zwei Adressen. Auf diesem PC: `http://localhost:8000`.
   Das Fenster muss offen bleiben, solange gearbeitet wird.

## Auf dem Mac

1. Python von python.org installieren (Version 3.10 oder neuer).
2. ZIP entpacken und `TMS starten (Mac).command` doppelklicken.
   Meldet macOS „nicht verifizierter Entwickler“: Rechtsklick auf die Datei → **Öffnen** → **Öffnen**.
   Klappt das nicht: Systemeinstellungen → Datenschutz & Sicherheit → „Dennoch öffnen“.
3. Der Browser öffnet sich nach ein paar Sekunden von selbst. Das Terminal-Fenster offen lassen.

## Von einem anderen PC

Im Browser die Adresse aus dem Startfenster öffnen, z. B. `http://BUERO-PC:8000`.
Klappt der Name nicht, die IP-Adresse des Hauptrechners nehmen (`ipconfig` → IPv4-Adresse), z. B. `http://192.168.1.20:8000`.

## Daten und Sicherung

Alles liegt im Ordner `daten`: die Datenbank `tms.db` und der Ordner `Exporte`.
**Diesen Ordner regelmäßig sichern** (z. B. täglich auf USB-Stick oder NAS kopieren).

## Datagate-Fahrplan einlesen

- Menü **Import** → XML-Datei hochladen, oder
- XML in `daten\Exporte` legen und **Ordner einlesen** klicken. Eingelesene Dateien wandern nach `daten\Exporte\eingelesen`.

Mehrfaches Einlesen ist ungefährlich: Ein älterer Export überschreibt nie einen neueren,
und Handeinträge (Ist-Zeiten, WAB, CCC, Fahrer, Anhänger, Bemerkungen) bleiben immer erhalten.

## Aufbau (für die Weiterentwicklung)

- `tms/core` – gemeinsame Tabellen: Touren, Abschnitte, Aufträge, Halteplätze, Änderungsprotokoll
- `tms/modules/<modul>` – je Thema ein Modul (Touren, später Frachtbriefe, Tank, Paletten …)
- `migrations` – Datenbank-Änderungen, werden beim Start automatisch eingespielt
- `tests` – automatische Prüfungen (`python -m pytest`)
- Menü **Datagate**: „Liste offener IstDaten“ (.xls) hochladen, ausgefüllte Datei herunterladen
- `docs/belege_format.md` – Format der Datei mit ausgelesenen Frachtbriefen
- Technik: Python, FastAPI, SQLAlchemy, SQLite (umstellbar auf PostgreSQL)
