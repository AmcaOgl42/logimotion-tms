# Format der Beleg-Datei (`belege_*.json`)

Claude liest Fotos von Frachtbriefen und Hof-Zetteln im Chat aus und liefert diese Datei.
Sie wird im TMS unter **Frachtbriefe → Hochladen** eingelesen.

```json
{
  "belege": [
    {
      "art": "frachtbrief",
      "belegnummer": "033890776",
      "foto": "IMG_2041.jpg",
      "tour": "20261106-3745",
      "auftraege": ["L 0046-410", "L 0046-411"],
      "wabs": ["623442", "619466"],
      "fahrer": "Stan Gelu",
      "kennzeichen": "KHMG902",
      "abfahrt": "07.11.2026 00:00",
      "ankunft": "07.11.2026 02:31",
      "unsicher": "Minute der Ankunft schwer lesbar"
    },
    {
      "art": "hofzettel",
      "foto": "IMG_2042.jpg",
      "ort": "Dorsten",
      "aktion": "bringen",
      "zeit": "07.11.2026 02:31",
      "wabs": ["623442", "619466"],
      "auftraege": ["L 0046-410", "L 0046-411"]
    }
  ]
}
```

## Regeln für das Auslesen

- Frachtbrief: Ist-Zeiten aus Feld 22 (Abfahrt) und Feld 23 (Ankunft), jeweils der Wert **hinter** dem Schrägstrich.
- Auftragsnummern aus Feld 12. Tournummer, wenn lesbar.
- Hof-Zettel: `aktion` = `holen` oder `bringen`, `zeit` = gedruckte Uhrzeit, `ort` = Standort.
- Alles, was nicht sicher lesbar ist, in `unsicher` beschreiben. Nichts raten: Unlesbare Felder weglassen.
- Datum so eintragen, wie es auf dem Beleg steht. Das TMS korrigiert Fahrten über Mitternacht selbst.

## Was das TMS damit macht

- Zuordnung über Tournummer und Auftragsnummer, sonst über WAB.
- Frachtbrief-Abfahrt → erster Abschnitt des Auftrags, Ankunft → letzter Abschnitt.
- Hof-Zettel „bringen“ → Ankunft am Abschnitt, der an diesem Ort endet. „holen“ → ungefähre Abfahrt (gelb).
- Vorrang: Hand > Hof-Zettel > Frachtbrief > Hof-Zettel „holen“. Handeinträge werden nie überschrieben.
- Ampel: grün = plausibel, gelb = bitte ansehen, rot = passt nicht (wird nicht automatisch übernommen).
