# Dawarich-Karte und Prüfung für Home Assistant

Zeigt den **Weg eines Tages aus [Dawarich](https://dawarich.app)** auf der Karte von Home Assistant – mit
Tagesnavigation, „24 Std.“ und einem Säulendiagramm je Stunde, das vergleicht, was Home Assistant an Dawarich
weitergegeben hat und was dort angekommen ist. Dazu eine **Selbstprüfung** des Wegs Handy → Home Assistant →
Dawarich alle 5 Minuten, mit Sensoren für Dashboard, Verlauf und eigene Meldungen.

*English: Shows the track of a day from Dawarich on the Home Assistant map (day navigation, last 24 hours, hourly
bars comparing positions sent by Home Assistant with points stored in Dawarich) and checks every 5 minutes whether
positions get from the phone via Home Assistant into Dawarich. Requires the Dawarich integration. German user
interface.*

## Voraussetzungen

- Home Assistant 2025.1 oder neuer.
- Die Dawarich-Integration für Home Assistant (**dawarich-home-assistant**, Domäne `dawarich`): Sie schickt
  jede Position des Handys an Dawarich. Adresse und API-Schlüssel liest diese Integration zur Laufzeit aus deren
  Eintrag – sie werden nirgends gespeichert oder ausgegeben.
- Das Tracking in der Dawarich-App bleibt aus, sonst kommt jede Position doppelt an (die Prüfung meldet das).

## Installation

1. **Einstellungen → Marketplace → ⋮ → Benutzerdefinierte Repositories** und
   `https://github.com/bryce2071/peBs-dawarich-Karte` als **Integration** hinzufügen.
2. „Dawarich-Karte und Prüfung“ installieren und Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Dawarich-Karte und Prüfung**: Handy (Tracker),
   optional Akkustand des Handys und den Sender-Sensor der Dawarich-Integration wählen (Vorschläge kommen aus der
   Dawarich-Integration).
4. Karte auf ein Dashboard legen:

   ```yaml
   type: custom:dawarich-karte
   zeitraum: heute     # oder 24h
   hoehe: 380
   ```

   Optional: `entity` (anderer Tracker), `titel`, `farbe`, `ha_farbe`, `diagramm: false`, `aktualisieren` (Sekunden).

   Beim Öffnen und bei jedem Wechsel des Tages zeigt die Karte den ganzen Weg (heute bzw. 24 Std. samt aktueller
   Position). Funktioniert mit der Karte von Home Assistant ab 2026.11 (MapLibre) und mit älteren Versionen (Leaflet).

## Was geprüft wird

| Prüfung | OK | Hinweis | Fehler |
| --- | --- | --- | --- |
| Handy → HA | letzte Position ≤ 45 min alt | länger ohne Position | ab 2 h unterwegs bzw. 6 h in einer Zone (mit Unterscheidung „Handy online, schickt aber keine Position“ / „meldet sich nicht“) |
| GPS | ≤ 100 m genau | ≤ 500 m | schlechter oder keine GPS-Quelle |
| HA → Dawarich | letzte Übertragung erfolgreich | – | Übertragungsfehler oder neue Positionen ohne Übertragung |
| Dawarich erreichbar | Health-Abfrage antwortet | – | keine Antwort |
| In Dawarich gespeichert | neuester Punkt höchstens 10 min älter als die letzte Position in HA | Positionen fehlen (> 5 %) oder eine zweite Quelle liefert Punkte | neue Positionen kommen nicht an |

Läuft alle 5 Minuten, 90 s nach dem Start, sofort bei einem Sendefehler und per Dienst `dawarich_karte.pruefen`.

## Sensoren

| Entität | Inhalt |
| --- | --- |
| `sensor.dawarich_pruefung` | OK / Hinweis / Fehler; Attribute `meldung`, `pruefungen` (je Prüfung Stufe und Text), `punkte_heute`, `ha_positionen_heute`, `letzter_punkt`, … |
| `binary_sensor.dawarich_problem_handy`, `_gps`, `_senden`, `_erreichbar`, `_gespeichert` | an = Hinweis oder Fehler (Geräteklasse *problem*), Attribute `stufe`, `text` |
| `sensor.dawarich_punkte_heute` | Punkte von heute in Dawarich |
| `sensor.dawarich_letzter_punkt` | Zeitpunkt des neuesten Punkts |
| `sensor.dawarich_ha_positionen_heute` | Positionen, die HA heute weitergegeben hat (Attribute `tag`, `ungenau` = ungenauer als 100 m); beginnt um Mitternacht bei 0 |

Beispiel für eine Markdown-Karte:

```yaml
type: markdown
content: >
  **{{ states('sensor.dawarich_pruefung') }}** – {{ state_attr('sensor.dawarich_pruefung', 'meldung') }}
```

## Dienste

- `dawarich_karte.punkte` (Antwort mit Daten): `zeitraum` (`tag` oder `24h`), `datum` (JJJJ-MM-TT, ohne = heute),
  `rohdaten` und `nur_zusammenfassung` zur Fehlersuche. Antwort: `punkte` = `[lat, lon, zeitstempel, quelle_nr]`
  (aufsteigend), `quellen_namen`, `quellen` (Anzahl je Quelle), `von`/`bis`, `dawarich_url`, `tracker`.
- `dawarich_karte.pruefen`: Prüfung sofort.

## Umstieg von der Pyscript-Fassung

`pyscript/dawarich.py` und `www/dawarich-karte.js` samt Dashboard-Ressource löschen. Wurde
`sensor.dawarich_ha_positionen_heute` bisher von einem eigenen Template-Sensor gezählt, diesen entfernen
(YAML-Paket löschen und die Entität unter **Einstellungen → Entitäten** löschen), damit die Integration dieselbe
Entitäts-ID bekommt – der Stand von heute wird übernommen. Danach Home Assistant neu starten und die Integration
hinzufügen. Die Karte ruft dann `dawarich_karte.punkte`; ein „Jetzt prüfen“-Knopf ruft `dawarich_karte.pruefen`.

## Lizenz

MIT
