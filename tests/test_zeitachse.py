"""Zeitachse: Besuche und Fahrten aus Dawarich (/api/v1/timeline) aufbereitet wie die Tagesansicht bei Google.

Alle Orte, Namen und Adressen sind erfunden.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from typing import Any

import ha_attrappe
from conftest import API_SCHLUESSEL, TRACKER, DawarichServer, dienst, einrichten, ortszeit

from custom_components.dawarich_karte import logik

HEIM = (52.0, 10.0)
FIRMA = (52.05, 10.08)
PIZZA = (52.03, 10.03)
TANKE = (52.035, 10.05)
HALLE = (52.06, 10.1)


def utc(tag: int, stunde: int, minute: int = 0) -> str:
    """Zeit so, wie Dawarich sie in der Zeitachse schickt (hier ein Dawarich-Konto in UTC)."""
    return datetime(2026, 11, tag, stunde, minute, tzinfo=UTC).isoformat()


def besuch(
    nr: int,
    von: str,
    bis: str,
    name: str,
    lat: float,
    lon: float,
    *,
    ort_id: int | None = None,
    eigener: str | None = None,
    status: str = "suggested",
    band: str | None = "high",
    stadt: str | None = "Musterstadt",
    fortsetzung: str | None = None,
) -> dict[str, Any]:
    """Ein Besuch wie Timeline::VisitEntries#build_visit_entry."""
    dauer = round((datetime.fromisoformat(bis) - datetime.fromisoformat(von)).total_seconds() / 60)
    ort = None if ort_id is None else {"name": name, "lat": lat, "lng": lon, "city": stadt, "country": "Germany"}
    return {
        "type": "visit",
        "visit_id": nr,
        "name": eigener or name,
        "editable_name": eigener,
        "status": status,
        "confidence_band": band,
        "place_id": ort_id,
        "center": None if ort_id is not None else {"lat": lat, "lng": lon},
        "point_count": 12,
        "tags": [],
        "started_at": von,
        "ended_at": bis,
        "duration": dauer,
        "place": ort,
        "area": None,
        "local_timezone": None,
        "continuation_of_date": fortsetzung,
        "day_duration": None,
    }


def fahrt(
    nr: int,
    von: str,
    bis: str,
    km: float,
    modus: str = "driving",
    fortsetzung: str | None = None,
    bewegt_s: float | None = None,
) -> dict[str, Any]:
    """Eine Fahrt wie Timeline::DayAssembler#build_journey_entry (distance_unit km, Dauer in Sekunden)."""
    sekunden = round((datetime.fromisoformat(bis) - datetime.fromisoformat(von)).total_seconds())
    return {
        "type": "journey",
        "track_id": nr,
        "started_at": von,
        "ended_at": bis,
        "duration": sekunden,
        "distance": km,
        "distance_unit": "km",
        "dominant_mode": modus,
        "avg_speed": round(km / max(sekunden, 1) * 3600, 1),
        "speed_unit": "km/h",
        "elevation_gain": 0,
        "elevation_loss": 0,
        "local_timezone": None,
        "continuation_of_date": fortsetzung,
        "day_distance": None,
        "day_duration": None,
        "moving_duration": round(sekunden * 0.9) if bewegt_s is None else bewegt_s,
    }


def tag(datum: str, eintraege: list[dict[str, Any]]) -> dict[str, Any]:
    return {"date": datum, "summary": {}, "bounds": None, "entries": eintraege, "notes": []}


def zonen_setzen(hass: ha_attrappe.FakeHass) -> None:
    hass.states.setzen(
        "zone.home", "1", {"friendly_name": "Musterhaus", "latitude": HEIM[0], "longitude": HEIM[1], "radius": 100}
    )
    hass.states.setzen(
        "zone.zuhause",
        "1",
        {"friendly_name": "Zuhause", "latitude": HEIM[0], "longitude": HEIM[1] + 0.00001, "radius": 80},
    )
    hass.states.setzen(
        "zone.firma",
        "0",
        {"friendly_name": "Firma", "latitude": FIRMA[0], "longitude": FIRMA[1], "radius": 148, "icon": "mdi:briefcase"},
    )


def ein_tag(server: DawarichServer) -> None:
    """Der 23.11. aus Sicht eines Dawarich-Kontos in UTC: Dawarich liefert zwei Tage, der Heimbesuch steht in beiden."""
    nacht = besuch(1, utc(22, 17, 40), utc(23, 6, 14), "Lindenweg, 5, Musterstadt, Bundesland", *HEIM, ort_id=1)
    server.tage = [
        tag(
            "2026-11-22",
            [
                besuch(9, utc(22, 10), utc(22, 11), "Bäckerei, Hauptstraße, 1, Musterstadt, Bundesland", 52.1, 10.1),
                nacht,
            ],
        ),
        tag(
            "2026-11-23",
            [
                {**nacht, "continuation_of_date": "2026-11-22", "day_duration": 374},
                fahrt(11, utc(23, 6, 14), utc(23, 6, 49), 20.3),
                besuch(
                    2,
                    utc(23, 6, 49),
                    utc(23, 11, 39),
                    "Muster GmbH, Gewerbestraße, 10, Beispieldorf, Bundesland",
                    *FIRMA,
                    ort_id=2,
                ),
                fahrt(12, utc(23, 11, 39), utc(23, 11, 49), 5.2),
                besuch(
                    3,
                    utc(23, 11, 49),
                    utc(23, 12, 34),
                    "Pizzeria Roma, Marktplatz, 3, Musterstadt, Bundesland",
                    *PIZZA,
                    ort_id=3,
                ),
                fahrt(13, utc(23, 12, 34), utc(23, 12, 42), 3.4, "unknown"),
                besuch(
                    4,
                    utc(23, 12, 42),
                    utc(23, 12, 52),
                    "Tankstelle, Hauptstraße, 12C, Musterstadt, Bundesland",
                    *TANKE,
                    ort_id=4,
                    band="low",
                ),
                fahrt(14, utc(23, 12, 52), utc(23, 12, 55), 2.0),
                besuch(5, utc(23, 12, 55), utc(23, 16, 43), "Unknown Location", FIRMA[0], FIRMA[1] + 0.0002),
                fahrt(15, utc(23, 16, 43), utc(23, 17, 0), 13.0),
                besuch(6, utc(23, 17, 0), utc(23, 18, 13), "Lindenweg, 5, Musterstadt, Bundesland", *HEIM, ort_id=1),
            ],
        ),
    ]
    # /api/v1/visits kennt die Adressen (place.address) – nicht für jeden Ort
    server.besuche = [
        {"id": 1, "started_at": utc(22, 17, 40), "place": {"id": 1, "address": "Lindenweg 5, 12345 Musterstadt"}},
        {"id": 3, "started_at": utc(23, 11, 49), "place": {"id": 3, "address": "Marktplatz 3, 12345 Musterstadt"}},
        {"id": 6, "started_at": utc(23, 17, 0), "place": {"id": 1, "address": "Lindenweg 5, 12345 Musterstadt"}},
    ]


async def test_ein_tag_wie_bei_google(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    ha_attrappe.UHR.stellen(ortszeit(23, 19, 28))
    zonen_setzen(hass)
    hass.states.setzen(TRACKER, "Zuhause", {"latitude": HEIM[0] + 0.0001, "longitude": HEIM[1]})
    ein_tag(server)
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse", datum="2026-11-23")
    assert antwort["ok"] is True and antwort["fehler"] is None and antwort["ist_heute"] is True
    e = antwort["eintraege"]
    kurz = [(x["art"], x.get("titel") or x.get("modus"), x["von"][11:16]) for x in e]
    assert kurz == [
        ("besuch", "Zuhause", "18:40"),
        ("fahrt", "driving", "07:14"),
        ("besuch", "Firma", "07:49"),
        ("fahrt", "driving", "12:39"),
        ("besuch", "Pizzeria Roma", "12:49"),
        ("fahrt", "unknown", "13:34"),
        ("besuch", "Tankstelle", "13:42"),
        ("fahrt", "driving", "13:52"),
        ("besuch", "Firma", "13:55"),
        ("fahrt", "driving", "17:43"),
        ("besuch", "Zuhause", "18:00"),
    ]
    nacht = e[0]
    assert nacht["vorher"] is True and nacht["von"] == "2026-11-22T18:40:00+01:00"
    assert nacht["bis"].startswith("2026-11-23T07:14")
    assert nacht["dauer_min"] == 434 and nacht["dauer_gesamt_min"] == 754
    assert (nacht["zone"], nacht["ort_art"], nacht["symbol"]) == ("zone.zuhause", "zuhause", "mdi:home")
    assert nacht["zusatz"] == "Lindenweg 5, 12345 Musterstadt" and nacht["laeuft"] is False
    assert e[1]["km"] == 20.3 and e[1]["dauer_min"] == 35 and e[1]["bewegt_min"] == 32
    firma = e[2]
    assert (firma["ort_art"], firma["symbol"], firma["zone"]) == ("zone", "mdi:briefcase", "zone.firma")
    assert firma["zusatz"] == "Muster GmbH, Gewerbestraße 10, Beispieldorf"
    assert e[4]["zusatz"] == "Marktplatz 3, 12345 Musterstadt" and e[4]["ort_art"] == "ort"
    tanke = e[6]
    assert tanke["zusatz"] == "Hauptstraße 12C, Musterstadt" and tanke["unsicher"] is True and tanke["dauer_min"] == 10
    assert e[8]["titel"] == "Firma" and e[8]["zusatz"] == ""  # „Unknown Location“ in der Zone
    jetzt_da = e[10]
    assert jetzt_da["laeuft"] is True and jetzt_da["dauer_min"] == 88 and jetzt_da["bis"].startswith("2026-11-23T19:13")
    assert antwort["zusammenfassung"] == {
        "km": 43.9,
        "fahrzeit_min": 73,
        "besuche": 6,
        "orte": 4,
        "modi": {"driving": 40.5},
    }
    assert all("_ort" not in x for x in e)
    # Abfragen: Zeitachse für den Tag, Adressen ab dem frühesten Besuch (Vortag); Schlüssel nur im Kopf
    aufrufe = {a["url"].split("/api/v1/")[1]: a for a in ha_attrappe.SITZUNG.aufrufe if "/api/v1/" in a["url"]}
    assert aufrufe["timeline"]["params"]["start_at"] == "2026-11-23T00:00:00+01:00"
    assert aufrufe["timeline"]["params"]["distance_unit"] == "km"
    assert aufrufe["visits"]["params"]["start_at"] == "2026-11-22T17:40:00+00:00"
    assert aufrufe["visits"]["headers"]["Authorization"] == "Bearer " + API_SCHLUESSEL
    assert "places/nearby" not in aufrufe  # alle Orte haben einen Namen
    assert API_SCHLUESSEL not in json.dumps(antwort)


async def test_handy_woanders_und_frueherer_tag(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    ha_attrappe.UHR.stellen(ortszeit(23, 19, 28))
    zonen_setzen(hass)
    hass.states.setzen(TRACKER, "not_home", {"latitude": 52.3, "longitude": 10.3})  # schon wieder unterwegs
    ein_tag(server)
    await einrichten(hass)
    heute = await dienst(hass, "zeitachse")
    assert heute["eintraege"][-1]["laeuft"] is False and heute["eintraege"][-1]["dauer_min"] == 73
    ha_attrappe.UHR.stellen(ortszeit(25, 8))
    vorgestern = await dienst(hass, "zeitachse", datum="2026-11-23", rohdaten=True)
    assert vorgestern["ist_heute"] is False and vorgestern["eintraege"][-1]["laeuft"] is False
    assert vorgestern["roh"]["zeitachse"]["days"][1]["date"] == "2026-11-23"


async def test_24_stunden(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    ha_attrappe.UHR.stellen(ortszeit(23, 13, 0))  # 24 h ab 22.11. 13:00
    ein_tag(server)
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse", zeitraum="24h")
    assert antwort["zeitraum"] == "24h" and antwort["datum"] is None
    e = antwort["eintraege"]
    # Bäckerei (22.11. 11–12 Uhr) liegt vor dem Zeitraum, alles ab 13:34 Uhr danach
    assert [x.get("titel") or x.get("modus") for x in e] == [
        "Lindenweg 5",
        "driving",
        "Muster GmbH",
        "driving",
        "Pizzeria Roma",
    ]
    # ohne Zonen: Name aus Dawarich, die Adresse ohne Wiederholung des Namens
    assert e[0]["vorher"] is False and e[0]["zusatz"] == "12345 Musterstadt" and e[0]["ort_art"] == "ort"
    assert e[-1]["nachher"] is True and e[-1]["dauer_min"] == 11  # 12:49–13:00 Uhr
    # Adressen erst ab dem frühesten Besuch, der in den Zeitraum reicht (nicht ab der Bäckerei)
    besuche = [a for a in ha_attrappe.SITZUNG.aufrufe if a["url"].endswith("/api/v1/visits")]
    assert besuche[-1]["params"]["start_at"] == "2026-11-22T17:40:00+00:00"


async def test_namen_wie_nach_dem_google_import(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    """Nach dem Import der Google-Zeitachse heißen viele Orte nur „Unknown“, „Home“ oder „Work“."""
    ha_attrappe.UHR.stellen(ortszeit(23, 20, 10))
    zonen_setzen(hass)
    hass.states.setzen(TRACKER, "Zuhause", {"latitude": HEIM[0], "longitude": HEIM[1]})
    server.tage = [
        tag(
            "2026-11-23",
            [
                besuch(1, utc(22, 12), utc(23, 6, 15), "Unknown", *HEIM, ort_id=1005, stadt=None),
                fahrt(10, utc(23, 6, 15), utc(23, 6, 50), 20.6),
                besuch(2, utc(23, 6, 50), utc(23, 11, 39), "Work", *FIRMA, ort_id=630, stadt=None),
                fahrt(11, utc(23, 7, 10), utc(23, 7, 26), 0.0, "unknown"),  # Stehen mit Zittern im Ort
                fahrt(12, utc(23, 11, 39), utc(23, 11, 49), 5.3),
                besuch(3, utc(23, 11, 49), utc(23, 12, 34), "Unknown", *PIZZA, ort_id=925, stadt=None),
                fahrt(13, utc(23, 12, 34), utc(23, 12, 42), 3.4, "cycling"),  # 25,5 km/h: glaubhaft
                besuch(4, utc(23, 12, 42), utc(23, 12, 52), "Unknown", *TANKE, ort_id=56, stadt=None),
                fahrt(14, utc(23, 12, 52), utc(23, 12, 55), 1.9, "cycling"),  # 38 km/h: kein Fahrrad
                besuch(5, utc(23, 12, 55), utc(23, 13, 30), "Work", *HALLE, ort_id=631, stadt=None),
                besuch(6, utc(23, 13, 40), utc(23, 16, 41), "Unknown", 52.08, 10.12, ort_id=57, stadt=None),
                fahrt(15, utc(23, 16, 41), utc(23, 17, 0), 17.8, "cycling", bewegt_s=91),  # 56 km/h, Unsinn
                besuch(7, utc(23, 17, 0), utc(23, 19, 2), "Zuhause", *HEIM, ort_id=1, stadt=None),
                fahrt(16, utc(23, 17, 27), utc(23, 17, 42), 0.0, "unknown"),
            ],
        )
    ]
    # Der Geocoder von Dawarich kennt die Umgebung
    server.umgebung = {
        logik.umgebung_schluessel(*PIZZA): [
            {"name": "Marktplatz", "latitude": PIZZA[0], "longitude": PIZZA[1], "osm_key": "highway"},
            {
                "name": "Pizzeria Roma",
                "latitude": PIZZA[0] + 0.0002,
                "longitude": PIZZA[1],
                "osm_key": "amenity",
                "osm_value": "restaurant",
                "street": "Marktplatz",
                "housenumber": "3",
                "postcode": "12345",
                "city": "Musterstadt",
            },
        ],
        logik.umgebung_schluessel(*TANKE): [
            {
                "name": "Tankstelle Müller",
                "latitude": TANKE[0],
                "longitude": TANKE[1] + 0.0003,
                "osm_key": "amenity",
                "osm_value": "fuel",
                "street": "Hauptstraße",
                "housenumber": "12C",
                "city": "Musterstadt",
            },
        ],
        # nur ein Haus ohne Namen in der Nähe → Adresse als Name
        (52.08, 10.12): [
            {
                "name": "Industriestraße 7",
                "latitude": 52.0801,
                "longitude": 10.12,
                "osm_key": "place",
                "osm_value": "house",
                "street": "Industriestraße",
                "housenumber": "7",
                "postcode": "12345",
                "city": "Beispieldorf",
            },
        ],
    }
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse", datum="2026-11-23")
    e = antwort["eintraege"]
    kurz = [(x.get("titel") or x.get("modus"), x.get("zusatz", "")) for x in e]
    assert kurz == [
        ("Zuhause", ""),  # Zone; „Unknown“ steht nicht als Adresse da
        ("driving", ""),
        ("Firma", ""),  # Zone; „Work“ ebenso nicht
        ("driving", ""),
        ("Pizzeria Roma", "Marktplatz 3, 12345 Musterstadt"),
        ("cycling", ""),
        ("Tankstelle Müller", "Hauptstraße 12C, Musterstadt"),
        ("driving", ""),  # 38 km/h im Schnitt: das war kein Fahrrad
        ("Arbeit", ""),  # „Work“ außerhalb der Zonen
        ("Industriestraße 7", "12345 Beispieldorf"),
        ("driving", ""),
        ("Zuhause", ""),
    ]
    pizza, tanke, halle = e[4], e[6], e[9]
    assert (pizza["symbol"], pizza["kategorie"], pizza["vermutet"]) == ("mdi:silverware-fork-knife", "essen", True)
    assert (tanke["symbol"], tanke["kategorie"]) == ("mdi:gas-station", "tanken")
    assert (e[8]["symbol"], e[8]["vermutet"]) == ("mdi:briefcase", False)
    assert halle["vermutet"] is True and halle["symbol"] == "mdi:map-marker"
    heimfahrt = e[10]
    assert heimfahrt["km"] == 17.8 and heimfahrt["bewegt_min"] is None  # 17,8 km in 91 s „in Bewegung“: Unsinn
    # Stehen im Ort steht nicht in der Liste, zählt nicht als Fahrzeit und hält „jetzt hier“ nicht auf
    assert all(x["art"] != "fahrt" or x["km"] >= 0.1 for x in e)
    assert e[-1]["laeuft"] is True
    assert antwort["zusammenfassung"]["fahrzeit_min"] == 35 + 10 + 8 + 3 + 19
    assert antwort["zusammenfassung"]["modi"] == {"driving": 45.6, "cycling": 3.4}
    # Die Umgebung wird gemerkt: beim nächsten Laden keine neue Abfrage
    nah = [a for a in ha_attrappe.SITZUNG.aufrufe if a["url"].endswith("/api/v1/places/nearby")]
    assert len(nah) == 3 and nah[0]["params"]["radius"] == "0.1"
    nochmal = await dienst(hass, "zeitachse", datum="2026-11-23")
    assert [x.get("titel") for x in nochmal["eintraege"]] == [x.get("titel") for x in e]
    assert len([a for a in ha_attrappe.SITZUNG.aufrufe if a["url"].endswith("/api/v1/places/nearby")]) == 3


async def test_umgebung_nicht_erreichbar(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    server.tage = [tag("2026-11-23", [besuch(3, utc(23, 7), utc(23, 8), "Unknown", *PIZZA, ort_id=925)])]
    server.status_umgebung = 500
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse")
    assert antwort["ok"] is True
    assert (antwort["eintraege"][0]["titel"], antwort["eintraege"][0]["ort_art"]) == ("Unbekannter Ort", "unbekannt")
    # nicht bei jedem Laden neu fragen
    await dienst(hass, "zeitachse")
    assert len([a for a in ha_attrappe.SITZUNG.aufrufe if a["url"].endswith("/api/v1/places/nearby")]) == 1
    # zur Fehlersuche (rohdaten) sofort neu fragen und zeigen, was Dawarich geliefert hat
    server.status_umgebung = 200
    server.umgebung = {
        logik.umgebung_schluessel(*PIZZA): [
            {"name": "Pizzeria Roma", "latitude": PIZZA[0], "longitude": PIZZA[1], "osm_key": "amenity",
             "osm_value": "restaurant"}
        ]
    }  # fmt: skip
    roh = await dienst(hass, "zeitachse", rohdaten=True)
    assert roh["eintraege"][0]["titel"] == "Pizzeria Roma"
    protokoll = roh["roh"]["umgebung"]
    assert protokoll[0]["ergebnis"] == "Pizzeria Roma" and protokoll[0]["orte"][0]["art"] == "amenity=restaurant"
    assert protokoll[0]["orte"][0]["abstand_m"] == 0
    assert (protokoll[1]["status"], protokoll[1]["fehler"]) == (500, "HTTP 500")


async def test_fehler(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    await einrichten(hass)
    server.status_zeitachse = 404
    alt = await dienst(hass, "zeitachse")
    assert alt["ok"] is False and "kennt die Zeitachse noch nicht" in alt["fehler"]
    server.status_zeitachse = 401
    schluessel = await dienst(hass, "zeitachse")
    assert schluessel["fehler"] == "Dawarich lehnt den API-Schlüssel ab"
    server.status_zeitachse = 200
    ein_tag(server)
    ha_attrappe.UHR.stellen(ortszeit(23, 20))
    server.status_besuche = 500
    ohne_adressen = await dienst(hass, "zeitachse")
    assert ohne_adressen["ok"] is True and "Adressen fehlen" in ohne_adressen["hinweis"]
    assert ohne_adressen["eintraege"][0]["zusatz"] == "Musterstadt"  # ohne Adresse: Rest des Dawarich-Namens
    server.erreichbar = False
    weg = await dienst(hass, "zeitachse")
    assert weg["ok"] is False and "keine Verbindung" in weg["fehler"]


async def test_ohne_dawarich_integration(hass: ha_attrappe.FakeHass) -> None:
    hass.config_entries.liste.clear()
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse")
    assert antwort["ok"] is False and antwort["fehler"] == "Die Dawarich-Integration ist nicht eingerichtet."


async def test_unlesbare_antwort(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    server.tage = [{"date": "2026-11-23", "entries": [{"type": "visit", "visit_id": [1], "started_at": utc(23, 6)}]}]
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse")
    assert antwort["ok"] is False and "ließ sich nicht lesen" in antwort["fehler"]


# ---------------------------------------------------------------- reine Logik


def test_name_teilen() -> None:
    assert logik.name_teilen("Tankstelle, Hauptstraße, 12C, Musterstadt, Bundesland") == (
        "Tankstelle",
        "Hauptstraße 12C, Musterstadt",
    )
    assert logik.name_teilen("Musterstadt, Bundesland") == ("Musterstadt", "Bundesland")
    assert logik.name_teilen("Freizeitpark") == ("Freizeitpark", "")
    assert logik.name_teilen("") == ("", "")
    assert logik.ist_platzhalter(" unknown ") and logik.ist_platzhalter("Unknown Location")
    assert not logik.ist_platzhalter("Unknowns Café")


def test_zonen_und_eigene_namen() -> None:
    jetzt = datetime(2026, 11, 23, 12, tzinfo=ha_attrappe.ZEITZONE)
    von = datetime(2026, 11, 23, tzinfo=ha_attrappe.ZEITZONE)
    bis = von + timedelta(days=1)
    zonen = [
        {"entity_id": "zone.home", "name": "Musterhaus", "lat": HEIM[0], "lon": HEIM[1], "radius": 100.0},
        {"entity_id": "zone.oma", "name": "Oma", "lat": 52.2, "lon": 10.2, "radius": 50.0, "icon": None},
    ]
    antwort = {
        "days": [
            tag(
                "2026-11-23",
                [
                    # 90 m vom Zuhause: nur in zone.home → heißt „Zuhause“, nicht „Musterhaus“
                    besuch(1, utc(23, 6), utc(23, 7), "Lindenweg, 7, Musterstadt, BL", HEIM[0] + 0.0008, HEIM[1]),
                    # selbst benannt in Dawarich – gilt auch in einer Zone
                    besuch(2, utc(23, 7, 10), utc(23, 8), "Kaffee bei Oma", 52.2, 10.2, eigener="Kaffee bei Oma"),
                    fahrt(3, utc(23, 8), utc(23, 8, 30), 0.4, "stationary"),
                    # eine Lücke von 60 min (keine Daten); 10 min zwischen den ersten beiden sind keine
                    besuch(4, utc(23, 9, 30), utc(23, 10), "Unknown Location", 52.3, 10.3),
                    {"type": "note", "started_at": utc(23, 11)},
                ],
            )
        ]
    }
    aus = logik.zeitachse_aufbereiten(antwort, None, von, bis, jetzt, zonen)
    e = aus["eintraege"]
    assert [x["art"] for x in e] == ["besuch", "besuch", "fahrt", "luecke", "besuch"]
    assert (e[0]["titel"], e[0]["zone"], e[0]["zusatz"]) == ("Zuhause", "zone.home", "Lindenweg 7, Musterstadt")
    assert (e[1]["titel"], e[1]["ort_art"], e[1]["symbol"]) == ("Kaffee bei Oma", "zone", "mdi:map-marker-radius")
    assert e[3]["dauer_min"] == 60 and e[3]["von"].startswith("2026-11-23T09:30")
    assert (e[4]["titel"], e[4]["ort_art"]) == ("Unbekannter Ort", "unbekannt")
    # „Kaum bewegt“ zählt nicht als Strecke
    assert aus["zusammenfassung"]["km"] == 0 and aus["zusammenfassung"]["fahrzeit_min"] == 0
    # nur der Ort ohne jeden Namen braucht die Umgebung
    assert logik.orte_ohne_namen(antwort, von, bis, zonen) == [(52.3, 10.3)]


def test_ort_aus_umgebung() -> None:
    ort = (52.0, 10.0)
    assert logik.ort_aus_umgebung({"places": []}, *ort) is None
    assert logik.ort_aus_umgebung("kaputt", *ort) is None
    # benannte Ziele weiter als 75 m zählen nicht, eine Adresse bis 150 m schon
    eisdiele = {"name": "Eisdiele", "latitude": 52.0009, "longitude": 10.0, "osm_key": "amenity", "osm_value": "cafe"}
    haus = {"name": "Gartenweg 1", "latitude": 52.0012, "longitude": 10.0, "osm_key": "place", "street": "Gartenweg"}
    haus["housenumber"] = "1"
    assert logik.ort_aus_umgebung({"places": [eisdiele, haus]}, *ort) == {
        "titel": "Gartenweg 1",
        "zusatz": "",
        "symbol": "mdi:map-marker",
        "kategorie": None,
    }
    laden = {"name": "Buchladen", "latitude": 52.0, "longitude": 10.0, "osm_key": "shop", "osm_value": "books"}
    assert logik.ort_aus_umgebung({"places": [laden]}, *ort)["symbol"] == "mdi:shopping"


def test_fahrt_ueber_mitternacht_und_unsinn() -> None:
    jetzt = datetime(2026, 11, 24, 9, tzinfo=ha_attrappe.ZEITZONE)
    von = datetime(2026, 11, 23, tzinfo=ha_attrappe.ZEITZONE)
    bis = von + timedelta(days=1)
    antwort = {
        "days": [
            tag("2026-11-23", [fahrt(1, utc(23, 22, 30), utc(23, 23, 30), 60.0, "train")]),
            "Unsinn",
            {"entries": [{"type": "visit", "started_at": "kaputt", "ended_at": None}, 5]},
        ]
    }
    aus = logik.zeitachse_aufbereiten(antwort, ["kein Besuch"], von, bis, jetzt, [])
    f = aus["eintraege"][0]
    # 23:30–00:30 Ortszeit: die Hälfte gehört zum 23.11.
    assert (f["km"], f["km_gesamt"], f["dauer_min"], f["nachher"]) == (30.0, 60.0, 30, True)
    assert aus["zusammenfassung"]["modi"] == {"train": 30.0}
    assert logik.zeitachse_aufbereiten(None, None, von, bis, jetzt, [])["eintraege"] == []
    assert logik.erster_besuch({"days": "kaputt"}, von) is None
