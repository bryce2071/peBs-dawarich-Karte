"""Konstanten der Integration Dawarich-Karte und Prüfung."""

from __future__ import annotations

DOMAIN = "dawarich_karte"
NAME = "Dawarich-Karte und Prüfung"
GERAET = "Dawarich"  # Gerätename = Vorsilbe der Entitätsnamen („Dawarich Prüfung“, „Dawarich Punkte heute“ …)
VERSION = "1.3.0"

# Die offizielle Dawarich-Integration (Adresse, API-Schlüssel, Sender-Sensor)
DAWARICH_DOMAIN = "dawarich"
HA_QUELLE = "Dawarich"  # tracker_id der Punkte aus HA (= Name des Dawarich-Eintrags)
SENDER_STANDARD = "sensor.dawarich_tracker"
VERSION_SENSOR = "sensor.dawarich_version"

# Entitäten (gleiche IDs wie die frühere Pyscript-Fassung)
STATUS = "sensor.dawarich_pruefung"
PUNKTE_HEUTE = "sensor.dawarich_punkte_heute"
LETZTER_PUNKT = "sensor.dawarich_letzter_punkt"
HA_ZAEHLER = "sensor.dawarich_ha_positionen_heute"
SIGNAL_AKTUALISIERT = f"{DOMAIN}_aktualisiert"

REIHE = ["handy", "gps", "senden", "erreichbar", "gespeichert"]
PRUEFUNGEN = {
    "handy": ("binary_sensor.dawarich_problem_handy", "Handy → HA", "mdi:cellphone-marker"),
    "gps": ("binary_sensor.dawarich_problem_gps", "GPS", "mdi:crosshairs-gps"),
    "senden": ("binary_sensor.dawarich_problem_senden", "HA → Dawarich", "mdi:upload-network-outline"),
    "erreichbar": ("binary_sensor.dawarich_problem_erreichbar", "Dawarich erreichbar", "mdi:nas"),
    "gespeichert": (
        "binary_sensor.dawarich_problem_gespeichert",
        "In Dawarich gespeichert",
        "mdi:database-check-outline",
    ),
}
RANG = {"ok": 0, "hinweis": 1, "fehler": 2}
STATUS_TEXT = {"ok": "OK", "hinweis": "Hinweis", "fehler": "Fehler"}
STATUS_ICON = {"ok": "mdi:check-circle-outline", "hinweis": "mdi:alert-outline", "fehler": "mdi:alert-circle-outline"}

# Grenzen der Prüfung
HANDY_HINWEIS_MIN = 45  # so lange ohne neue Position ist normal (ruhendes Handy meldet sich etwa alle 15–20 min)
HANDY_FEHLER_MIN = 120  # unterwegs (in keiner Zone): ab hier Fehler
HANDY_ZONE_FEHLER_MIN = 360  # in einer Zone: erst ab 6 h Fehler
AKKU_ONLINE_MIN = 60  # Akku-Meldung so jung → Handy ist online
GPS_GUT_M = 50
GPS_GROB_M = 100  # bis hier OK (WLAN/Mobilfunk-Ortung drinnen meist ±100 m)
GPS_HINWEIS_M = 500
RUECKSTAND_MIN = 10  # um so viel darf die letzte HA-Position jünger sein als der letzte Dawarich-Punkt
SENDER_START_S = 120  # so lange nach dem Start der Dawarich-Integration ist „unknown“ normal
FEHLEN_MIN = 5  # Vollständigkeit erst ab so vielen Positionen aus HA prüfen
FEHLEN_ANTEIL = 0.05

# Zeitplan
PRUEFEN_MINUTEN = "/5"  # alle 5 Minuten
PRUEFEN_START_S = 90  # nach dem Start (Integration und Tracker erst laden lassen)
LETZTER_PUNKT_TAGE = 60  # ohne Punkte heute: neuesten Punkt der letzten 60 Tage suchen

# Abfragen bei Dawarich
ZEITLIMIT_HEALTH_S = 10
ZEITLIMIT_PUNKTE_S = 30
ZEITLIMIT_ZEITACHSE_S = 30
PRO_SEITE = 1000
MAX_SEITEN = 40

# Zeitachse (Besuche und Fahrten aus Dawarich, wie die Tagesansicht der Google-Zeitachse)
LUECKE_MIN = 45  # so lange ohne Besuch und Fahrt zwischen zwei Einträgen = Lücke (wie in Dawarich)
LAEUFT_MIN = 60  # letzter Besuch heute endete höchstens so lange vor jetzt …
LAEUFT_M = 250  # … und das Handy ist noch so nah dran → Aufenthalt läuft noch
ZUHAUSE = "Zuhause"  # Name für zone.home (statt des Ortsnamens aus den Einstellungen)
UNBEKANNTER_ORT = "Unbekannter Ort"
DAWARICH_UNBEKANNT = ("Unknown Location", "Suggested place")  # Platzhalternamen von Dawarich
MODI = (
    "unknown",
    "stationary",
    "walking",
    "running",
    "cycling",
    "driving",
    "bus",
    "train",
    "flying",
    "boat",
    "motorcycle",
)

# Karte (wird auf allen Dashboards automatisch geladen)
STATIC_URL = "/dawarich_karte_dateien"
KARTE_DATEI = "dawarich-karte.js"
KARTE_URL = f"{STATIC_URL}/{KARTE_DATEI}?v={VERSION}"

# Optionen der Integration
OPT_TRACKER = "tracker"  # device_tracker des Handys
OPT_AKKU = "akku"  # Akkustand des Handys (zeigt, ob das Handy online ist)
OPT_SENDER = "sender"  # Sensor der Dawarich-Integration mit dem Ergebnis der letzten Übertragung
OPT_EINTRAG = "dawarich_eintrag"  # Eintrag der Dawarich-Integration ("" = erster)

# Dienste
DIENSTE = ("punkte", "pruefen", "zeitachse")
NUR_ANTWORT = ("punkte", "zeitachse")

# Frühere Pyscript-Fassung (pyscript/dawarich.py): solange sie läuft, wartet die Integration
PYSCRIPT_DIENST = ("pyscript", "dawarich_punkte")
