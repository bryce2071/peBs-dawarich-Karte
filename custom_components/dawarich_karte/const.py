"""Konstanten der Integration Dawarich-Karte und Prüfung."""

from __future__ import annotations

DOMAIN = "dawarich_karte"
NAME = "Dawarich-Karte und Prüfung"
GERAET = "Dawarich"  # Gerätename = Vorsilbe der Entitätsnamen („Dawarich Prüfung“, „Dawarich Punkte heute“ …)
VERSION = "1.4.1"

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
ZEITLIMIT_UMGEBUNG_S = 10
UMGEBUNG_BUDGET_S = 15  # so lange höchstens je Aufruf nach Namen für Orte suchen
PRO_SEITE = 1000
MAX_SEITEN = 40

# Zeitachse (Besuche und Fahrten aus Dawarich, wie die Tagesansicht der Google-Zeitachse)
LUECKE_MIN = 45  # so lange ohne Besuch und Fahrt zwischen zwei Einträgen = Lücke (wie in Dawarich)
LAEUFT_MIN = 60  # letzter Besuch heute endete höchstens so lange vor jetzt …
LAEUFT_M = 250  # … und das Handy ist noch so nah dran → Aufenthalt läuft noch
ZUHAUSE = "Zuhause"  # Name für zone.home (statt des Ortsnamens aus den Einstellungen)
UNBEKANNTER_ORT = "Unbekannter Ort"
# Platzhalter statt eines Namens (Dawarich selbst und der Import der Google-Zeitachse, kleingeschrieben)
PLATZHALTER = (
    "unknown location",
    "suggested place",
    "unknown",
    "unknown place",
    "frequent place",
    "searched address",
    "aliased location",
)
ORTSARTEN = {"home": "Zuhause", "work": "Arbeit"}  # Google-Import: nur die Art des Orts statt eines Namens
MIN_FAHRT_KM = 0.1  # kürzere „Fahrten“ (Stehen mit Zittern im Ort) stehen nicht in der Liste
# Höchste glaubhafte Durchschnittsgeschwindigkeit (km/h) – schneller war es kein Fußweg bzw. keine Radfahrt
MODUS_GRENZE_KMH = {"walking": 10, "running": 20, "cycling": 35}
MAX_KMH_STRASSE = 160  # schneller „in Bewegung“ ist unmöglich → Angabe der Bewegungszeit weglassen
# Orte ohne Namen: Umgebung über den Geocoder von Dawarich (/api/v1/places/nearby)
UMGEBUNG_RADIUS_KM = 0.1
UMGEBUNG_M = 75  # so nah muss ein benannter Ort (Restaurant, Tankstelle …) liegen
UMGEBUNG_MAX_ABFRAGEN = 8  # neue Abfragen je Aufruf (der Rest beim nächsten Laden)
UMGEBUNG_GUELTIG_S = 7 * 24 * 3600  # gefundene Namen so lange merken
UMGEBUNG_LEER_S = 30 * 60  # nichts gefunden (oder Geocoder ausgelastet): so lange nicht neu fragen
POI_ARTEN = (
    "amenity",
    "shop",
    "tourism",
    "leisure",
    "office",
    "craft",
    "healthcare",
    "historic",
    "sport",
    "club",
    "public_transport",
    "railway",
    "aeroway",
    "building",
    "man_made",
    "emergency",
)
# Symbol und Farbe je Art des Orts (OpenStreetMap osm_key/osm_value)
KATEGORIEN = {
    ("amenity", "restaurant"): ("mdi:silverware-fork-knife", "essen"),
    ("amenity", "fast_food"): ("mdi:food", "essen"),
    ("amenity", "cafe"): ("mdi:coffee", "essen"),
    ("amenity", "ice_cream"): ("mdi:ice-cream", "essen"),
    ("amenity", "bar"): ("mdi:glass-cocktail", "essen"),
    ("amenity", "pub"): ("mdi:glass-mug-variant", "essen"),
    ("amenity", "biergarten"): ("mdi:glass-mug-variant", "essen"),
    ("shop", "bakery"): ("mdi:baguette", "essen"),
    ("amenity", "fuel"): ("mdi:gas-station", "tanken"),
    ("amenity", "charging_station"): ("mdi:ev-station", "tanken"),
    ("amenity", "parking"): ("mdi:parking", None),
    ("amenity", "pharmacy"): ("mdi:pharmacy", None),
    ("amenity", "hospital"): ("mdi:hospital-building", None),
    ("amenity", "doctors"): ("mdi:doctor", None),
    ("amenity", "dentist"): ("mdi:tooth-outline", None),
    ("amenity", "school"): ("mdi:school", None),
    ("amenity", "kindergarten"): ("mdi:teddy-bear", None),
    ("amenity", "bank"): ("mdi:bank", None),
    ("amenity", "post_office"): ("mdi:email-outline", None),
    ("amenity", "place_of_worship"): ("mdi:church", None),
    ("tourism", "hotel"): ("mdi:bed", None),
    ("leisure", "park"): ("mdi:tree", None),
    ("leisure", "fitness_centre"): ("mdi:dumbbell", None),
    ("leisure", "sports_centre"): ("mdi:dumbbell", None),
    ("leisure", "swimming_pool"): ("mdi:pool", None),
    ("railway", "station"): ("mdi:train", None),
    ("shop", "supermarket"): ("mdi:cart", None),
}
KATEGORIE_ART = {
    "shop": ("mdi:shopping", None),
    "office": ("mdi:office-building", None),
    "craft": ("mdi:tools", None),
    "healthcare": ("mdi:medical-bag", None),
    "tourism": ("mdi:camera", None),
    "leisure": ("mdi:tree", None),
}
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
