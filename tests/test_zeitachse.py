"""Zeitachse: Besuche und Fahrten aus Dawarich (/api/v1/timeline) aufbereitet wie die Tagesansicht bei Google."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from typing import Any

import ha_attrappe
from conftest import API_SCHLUESSEL, TRACKER, DawarichServer, dienst, einrichten, ortszeit

from custom_components.dawarich_karte import logik

HEIM = (48.77285, 8.16465)
ARBEIT = (48.67647, 8.10299)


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
    stadt: str = "Bühl",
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
    nr: int, von: str, bis: str, km: float, modus: str = "driving", fortsetzung: str | None = None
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
        "moving_duration": round(sekunden * 0.9),
    }


def tag(datum: str, eintraege: list[dict[str, Any]]) -> dict[str, Any]:
    return {"date": datum, "summary": {}, "bounds": None, "entries": eintraege, "notes": []}


def zonen_setzen(hass: ha_attrappe.FakeHass) -> None:
    hass.states.setzen(
        "zone.home", "1", {"friendly_name": "BohnAsternweg", "latitude": HEIM[0], "longitude": HEIM[1], "radius": 100}
    )
    hass.states.setzen(
        "zone.zuhause",
        "1",
        {"friendly_name": "Zuhause", "latitude": HEIM[0], "longitude": HEIM[1] + 0.00001, "radius": 80},
    )
    hass.states.setzen(
        "zone.print_equipment",
        "0",
        {
            "friendly_name": "Print Equipment",
            "latitude": 48.6764686,
            "longitude": 8.1029887,
            "radius": 148,
            "icon": "mdi:briefcase",
        },
    )


def tag_wie_bei_google(server: DawarichServer) -> None:
    """Der 23.11. aus Sicht eines Dawarich-Kontos in UTC: Dawarich liefert zwei Tage, der Heimbesuch steht in beiden."""
    nacht = besuch(1, utc(22, 17, 40), utc(23, 6, 14), "Asternweg, 11, Sinzheim, Baden-Württemberg", *HEIM, ort_id=1)
    server.tage = [
        tag(
            "2026-11-22",
            [
                besuch(9, utc(22, 10), utc(22, 11), "Bäckerei, Hauptstraße, 1, Bühl, Baden-Württemberg", 48.7, 8.1),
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
                    "Print Equipment GmbH & Co. KG, Im Stühlinger, 10, Ottersweier, Baden-Württemberg",
                    *ARBEIT,
                    ort_id=2,
                ),
                fahrt(12, utc(23, 11, 39), utc(23, 11, 49), 5.2),
                besuch(
                    3,
                    utc(23, 11, 49),
                    utc(23, 12, 34),
                    "Tamnak Thai Restaurant, Mühlenstraße, 30, Bühl, Baden-Württemberg",
                    48.6955,
                    8.1351,
                    ort_id=3,
                ),
                fahrt(13, utc(23, 12, 34), utc(23, 12, 42), 3.4, "unknown"),
                besuch(
                    4,
                    utc(23, 12, 42),
                    utc(23, 12, 52),
                    "Shell, Robert-Bosch-Straße, 12C, Bühl, Baden-Württemberg",
                    48.7012,
                    8.1203,
                    ort_id=4,
                    band="low",
                ),
                fahrt(14, utc(23, 12, 52), utc(23, 12, 55), 2.0),
                besuch(5, utc(23, 12, 55), utc(23, 16, 43), "Unknown Location", ARBEIT[0], ARBEIT[1] + 0.0002),
                fahrt(15, utc(23, 16, 43), utc(23, 17, 0), 13.0),
                besuch(
                    6, utc(23, 17, 0), utc(23, 18, 13), "Asternweg, 11, Sinzheim, Baden-Württemberg", *HEIM, ort_id=1
                ),
            ],
        ),
    ]
    # /api/v1/visits kennt die Adressen (place.address) – nicht für jeden Ort
    server.besuche = [
        {"id": 1, "started_at": utc(22, 17, 40), "place": {"id": 1, "address": "Asternweg 11, 76547 Sinzheim"}},
        {"id": 3, "started_at": utc(23, 11, 49), "place": {"id": 3, "address": "Mühlenstraße 30, 77815 Bühl"}},
        {"id": 6, "started_at": utc(23, 17, 0), "place": {"id": 1, "address": "Asternweg 11, 76547 Sinzheim"}},
    ]


async def test_tag_wie_bei_google(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    ha_attrappe.UHR.stellen(ortszeit(23, 19, 28))
    zonen_setzen(hass)
    hass.states.setzen(TRACKER, "Zuhause", {"latitude": HEIM[0] + 0.0001, "longitude": HEIM[1]})
    tag_wie_bei_google(server)
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse", datum="2026-11-23")
    assert antwort["ok"] is True and antwort["fehler"] is None and antwort["ist_heute"] is True
    e = antwort["eintraege"]
    kurz = [(x["art"], x.get("titel") or x.get("modus"), x["von"][11:16]) for x in e]
    assert kurz == [
        ("besuch", "Zuhause", "18:40"),
        ("fahrt", "driving", "07:14"),
        ("besuch", "Print Equipment", "07:49"),
        ("fahrt", "driving", "12:39"),
        ("besuch", "Tamnak Thai Restaurant", "12:49"),
        ("fahrt", "unknown", "13:34"),
        ("besuch", "Shell", "13:42"),
        ("fahrt", "driving", "13:52"),
        ("besuch", "Print Equipment", "13:55"),
        ("fahrt", "driving", "17:43"),
        ("besuch", "Zuhause", "18:00"),
    ]
    nacht = e[0]
    assert (
        nacht["vorher"] is True
        and nacht["von"] == "2026-11-22T18:40:00+01:00"
        and nacht["bis"].startswith("2026-11-23T07:14")
    )
    assert nacht["dauer_min"] == 434 and nacht["dauer_gesamt_min"] == 754
    assert (nacht["zone"], nacht["ort_art"], nacht["symbol"]) == ("zone.zuhause", "zuhause", "mdi:home")
    assert nacht["zusatz"] == "Asternweg 11, 76547 Sinzheim" and nacht["laeuft"] is False
    assert e[1]["km"] == 20.3 and e[1]["dauer_min"] == 35 and e[1]["bewegt_min"] == 32
    arbeit = e[2]
    assert (arbeit["ort_art"], arbeit["symbol"], arbeit["zone"]) == ("zone", "mdi:briefcase", "zone.print_equipment")
    assert arbeit["zusatz"] == "Print Equipment GmbH & Co. KG, Im Stühlinger 10, Ottersweier"
    assert e[4]["zusatz"] == "Mühlenstraße 30, 77815 Bühl" and e[4]["ort_art"] == "ort"
    shell = e[6]
    assert shell["zusatz"] == "Robert-Bosch-Straße 12C, Bühl" and shell["unsicher"] is True and shell["dauer_min"] == 10
    assert e[8]["titel"] == "Print Equipment" and e[8]["zusatz"] == ""  # „Unknown Location“ in der Zone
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
    assert API_SCHLUESSEL not in json.dumps(antwort)


async def test_handy_woanders_und_frueherer_tag(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    ha_attrappe.UHR.stellen(ortszeit(23, 19, 28))
    zonen_setzen(hass)
    hass.states.setzen(TRACKER, "not_home", {"latitude": 48.9, "longitude": 8.3})  # schon wieder unterwegs
    tag_wie_bei_google(server)
    await einrichten(hass)
    heute = await dienst(hass, "zeitachse")
    assert heute["eintraege"][-1]["laeuft"] is False and heute["eintraege"][-1]["dauer_min"] == 73
    ha_attrappe.UHR.stellen(ortszeit(25, 8))
    vorgestern = await dienst(hass, "zeitachse", datum="2026-11-23", rohdaten=True)
    assert vorgestern["ist_heute"] is False and vorgestern["eintraege"][-1]["laeuft"] is False
    assert vorgestern["roh"]["zeitachse"]["days"][1]["date"] == "2026-11-23"


async def test_24_stunden(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    ha_attrappe.UHR.stellen(ortszeit(23, 13, 0))  # 24 h ab 22.11. 13:00
    tag_wie_bei_google(server)
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse", zeitraum="24h")
    assert antwort["zeitraum"] == "24h" and antwort["datum"] is None
    e = antwort["eintraege"]
    # Bäckerei (22.11. 11–12 Uhr) liegt vor dem Zeitraum, alles ab 13:34 Uhr danach
    assert [x.get("titel") or x.get("modus") for x in e] == [
        "Asternweg 11",
        "driving",
        "Print Equipment GmbH & Co. KG",
        "driving",
        "Tamnak Thai Restaurant",
    ]
    # ohne Zonen: Name aus Dawarich, die Adresse ohne Wiederholung des Namens
    assert e[0]["vorher"] is False and e[0]["zusatz"] == "76547 Sinzheim" and e[0]["ort_art"] == "ort"
    assert e[-1]["nachher"] is True and e[-1]["dauer_min"] == 11  # 12:49–13:00 Uhr
    # Adressen erst ab dem frühesten Besuch, der in den Zeitraum reicht (nicht ab der Bäckerei)
    besuche = [a for a in ha_attrappe.SITZUNG.aufrufe if a["url"].endswith("/api/v1/visits")]
    assert besuche[-1]["params"]["start_at"] == "2026-11-22T17:40:00+00:00"


async def test_fehler(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    await einrichten(hass)
    server.status_zeitachse = 404
    alt = await dienst(hass, "zeitachse")
    assert alt["ok"] is False and "kennt die Zeitachse noch nicht" in alt["fehler"]
    server.status_zeitachse = 401
    schluessel = await dienst(hass, "zeitachse")
    assert schluessel["fehler"] == "Dawarich lehnt den API-Schlüssel ab"
    server.status_zeitachse = 200
    tag_wie_bei_google(server)
    ha_attrappe.UHR.stellen(ortszeit(23, 20))
    server.status_besuche = 500
    ohne_adressen = await dienst(hass, "zeitachse")
    assert ohne_adressen["ok"] is True and "Adressen fehlen" in ohne_adressen["hinweis"]
    assert ohne_adressen["eintraege"][0]["zusatz"] == "Sinzheim"  # ohne Adresse: Rest des Dawarich-Namens
    server.erreichbar = False
    weg = await dienst(hass, "zeitachse")
    assert weg["ok"] is False and "keine Verbindung" in weg["fehler"]


async def test_ohne_dawarich_integration(hass: ha_attrappe.FakeHass) -> None:
    hass.config_entries.liste.clear()
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse")
    assert antwort["ok"] is False and antwort["fehler"] == "Die Dawarich-Integration ist nicht eingerichtet."


# ---------------------------------------------------------------- reine Logik


def test_name_teilen() -> None:
    assert logik.name_teilen("Shell, Robert-Bosch-Straße, 12C, Bühl, Baden-Württemberg") == (
        "Shell",
        "Robert-Bosch-Straße 12C, Bühl",
    )
    assert logik.name_teilen("Bühl, Baden-Württemberg") == ("Bühl", "Baden-Württemberg")
    assert logik.name_teilen("Europa-Park") == ("Europa-Park", "")
    assert logik.name_teilen("") == ("", "")


def test_zonen_und_eigene_namen() -> None:
    jetzt = datetime(2026, 11, 23, 12, tzinfo=ha_attrappe.ZEITZONE)
    von = datetime(2026, 11, 23, tzinfo=ha_attrappe.ZEITZONE)
    bis = von + timedelta(days=1)
    zonen = [
        {"entity_id": "zone.home", "name": "BohnAsternweg", "lat": HEIM[0], "lon": HEIM[1], "radius": 100.0},
        {"entity_id": "zone.oma", "name": "Oma", "lat": 48.8, "lon": 8.2, "radius": 50.0, "icon": None},
    ]
    antwort = {
        "days": [
            tag(
                "2026-11-23",
                [
                    # 90 m vom Zuhause: nur in zone.home → heißt „Zuhause“, nicht „BohnAsternweg“
                    besuch(1, utc(23, 6), utc(23, 7), "Asternweg, 13, Sinzheim, BW", HEIM[0] + 0.0008, HEIM[1]),
                    # selbst benannt in Dawarich – gilt auch in einer Zone
                    besuch(2, utc(23, 7, 10), utc(23, 8), "Kaffee bei Oma", 48.8, 8.2, eigener="Kaffee bei Oma"),
                    fahrt(3, utc(23, 8), utc(23, 8, 30), 0.4, "stationary"),
                    # eine Lücke von 60 min (keine Daten); 10 min zwischen den ersten beiden sind keine
                    besuch(4, utc(23, 9, 30), utc(23, 10), "Unknown Location", 48.9, 8.3),
                    {"type": "note", "started_at": utc(23, 11)},
                ],
            )
        ]
    }
    aus = logik.zeitachse_aufbereiten(antwort, None, von, bis, jetzt, zonen)
    e = aus["eintraege"]
    assert [x["art"] for x in e] == ["besuch", "besuch", "fahrt", "luecke", "besuch"]
    assert (e[0]["titel"], e[0]["zone"], e[0]["zusatz"]) == ("Zuhause", "zone.home", "Asternweg 13, Sinzheim")
    assert (e[1]["titel"], e[1]["ort_art"], e[1]["symbol"]) == ("Kaffee bei Oma", "zone", "mdi:map-marker-radius")
    assert e[3]["dauer_min"] == 60 and e[3]["von"].startswith("2026-11-23T09:30")
    assert (e[4]["titel"], e[4]["ort_art"]) == ("Unbekannter Ort", "unbekannt")
    # „Kaum bewegt“ zählt nicht als Strecke
    assert aus["zusammenfassung"]["km"] == 0 and aus["zusammenfassung"]["fahrzeit_min"] == 0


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


async def test_unlesbare_antwort(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    server.tage = [{"date": "2026-11-23", "entries": [{"type": "visit", "visit_id": [1], "started_at": utc(23, 6)}]}]
    await einrichten(hass)
    antwort = await dienst(hass, "zeitachse")
    assert antwort["ok"] is False and "ließ sich nicht lesen" in antwort["fehler"]
