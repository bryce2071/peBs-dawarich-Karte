"""Ablauf: Einrichten, Punkte für die Karte, Selbstprüfung, Zähler – ohne den API-Schlüssel preiszugeben."""

from __future__ import annotations

from datetime import timedelta
import json

import ha_attrappe
from conftest import (
    AKKU,
    API_SCHLUESSEL,
    SENDER,
    TRACKER,
    DawarichServer,
    dienst,
    einrichten,
    ortszeit,
    tracker_setzen,
    zustand,
)

from custom_components.dawarich_karte import const

PROBLEME = ["handy", "gps", "senden", "erreichbar", "gespeichert"]


def alles_text(hass: ha_attrappe.FakeHass) -> str:
    return "\n".join(json.dumps([s.state, s.attributes], default=str) for s in hass.states.async_all())


async def test_einrichten_legt_entitaeten_mit_alten_ids_an(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    hass.states.setzen("sensor.dawarich_pruefung", "OK")  # Zustand der Pyscript-Fassung (ohne Registry-Eintrag)
    await einrichten(hass)
    for eid in [
        "sensor.dawarich_pruefung",
        "sensor.dawarich_punkte_heute",
        "sensor.dawarich_letzter_punkt",
        "sensor.dawarich_ha_positionen_heute",
    ] + [f"binary_sensor.dawarich_problem_{k}" for k in PROBLEME]:
        assert eid in hass.entitaeten, eid
    assert zustand(hass).state == "unknown"  # erste Prüfung erst 90 s nach dem Start
    assert [v for v, _ in hass.spaeter] == [90]
    assert hass.extra_js == [f"/dawarich_karte_dateien/dawarich-karte.js?v={const.VERSION}"]


async def test_pruefung_alles_in_ordnung(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    for stunde, minute in ((8, 50), (8, 55), (9, 0)):
        server.punkt(ortszeit(23, stunde, minute))
    await einrichten(hass)
    for _ in range(3):
        hass.zustand_aendern(TRACKER, "not_home", {"latitude": 52.0, "longitude": 10.0, "gps_accuracy": 10})
    await hass.spaeter_ausloesen()
    s = zustand(hass)
    assert s.state == "OK" and s.attributes["meldung"] == "Alles in Ordnung"
    assert s.attributes["punkte_heute"] == 3 and s.attributes["ha_positionen_heute"] == 3
    assert s.attributes["dawarich_version"] == "1.23.0"
    assert all(zustand(hass, f"binary_sensor.dawarich_problem_{k}").state == "off" for k in PROBLEME)
    assert zustand(hass, "sensor.dawarich_punkte_heute").state == "3"
    assert zustand(hass, "sensor.dawarich_letzter_punkt").state.startswith("2026-11-23T08:00:00")
    assert API_SCHLUESSEL not in alles_text(hass)
    # Der Schlüssel ging nur als Kopfzeile an die Punkte-Abfrage
    kopf = [a["headers"].get("Authorization") for a in ha_attrappe.SITZUNG.aufrufe]
    assert f"Bearer {API_SCHLUESSEL}" in kopf and "Authorization" not in ha_attrappe.SITZUNG.aufrufe[0]["headers"]


async def test_positionen_kommen_nicht_an(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    server.punkt(ortszeit(23, 7, 0))  # letzter Punkt 07:00, HA hat um 08:58 eine neue Position
    await einrichten(hass)
    erg = await dienst(hass, "pruefen")
    assert erg["stufe"] == "fehler"
    s = zustand(hass)
    assert s.state == "Fehler" and s.attributes["meldung"].startswith(
        "In Dawarich gespeichert: Neue Positionen kommen nicht"
    )
    assert zustand(hass, "binary_sensor.dawarich_problem_gespeichert").attributes["stufe"] == "fehler"


async def test_dawarich_nicht_erreichbar_und_schluessel_falsch(
    hass: ha_attrappe.FakeHass, server: DawarichServer
) -> None:
    await einrichten(hass)
    server.erreichbar = False
    await dienst(hass, "pruefen")
    p = {x["schluessel"]: x for x in zustand(hass).attributes["pruefungen"]}
    assert p["erreichbar"]["text"] == "Dawarich antwortet nicht (keine Verbindung)."
    assert p["gespeichert"]["stufe"] == "fehler"
    server.erreichbar = True
    hass.config_entries.liste[0].data["api_key"] = "falsch"
    await dienst(hass, "pruefen")
    p = {x["schluessel"]: x for x in zustand(hass).attributes["pruefungen"]}
    assert p["gespeichert"]["text"] == "Dawarich lehnt den API-Schlüssel ab."


async def test_sendefehler_loest_pruefung_sofort_aus(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    await einrichten(hass)
    hass.zustand_aendern(SENDER, "error")
    await hass.warten()
    p = {x["schluessel"]: x for x in zustand(hass).attributes["pruefungen"]}
    assert p["senden"]["stufe"] == "fehler"
    assert zustand(hass, "binary_sensor.dawarich_problem_senden").state == "on"


async def test_zweite_quelle_und_fehlende_positionen(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    for minute in range(0, 50, 10):
        server.punkt(ortszeit(23, 8, minute))
    server.punkt(ortszeit(23, 8, 55), quelle="App")
    await einrichten(hass)
    for _ in range(20):  # HA hat 20 weitergegeben, in Dawarich aus HA nur 5
        hass.zustand_aendern(TRACKER, "not_home", {"latitude": 52.0, "longitude": 10.0, "gps_accuracy": 10})
    await dienst(hass, "pruefen")
    p = {x["schluessel"]: x for x in zustand(hass).attributes["pruefungen"]}
    assert p["gespeichert"]["stufe"] == "hinweis"
    assert "Heute fehlen etwa 15 Positionen (HA hat 20 weitergegeben, in Dawarich sind 5)." in p["gespeichert"]["text"]
    assert "zweiten Quelle (App: 1)" in p["gespeichert"]["text"]


async def test_ohne_punkte_heute_sucht_den_letzten(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    server.punkt(ortszeit(20, 18, 30))
    tracker_setzen(hass, vor_min=30, zonen=["zone.home"])
    await einrichten(hass)
    await dienst(hass, "pruefen")
    assert zustand(hass).attributes["letzter_punkt"].startswith("2026-11-20T17:30:00")
    letzte = ha_attrappe.SITZUNG.aufrufe[-1]["params"]
    assert (letzte["order"], letzte["per_page"]) == ("desc", "1")


async def test_punkte_fuer_die_karte(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    for i in range(2500):  # drei Seiten zu 1000
        server.punkt(ortszeit(22, 6) + timedelta(seconds=20 * i))
    server.punkt(ortszeit(22, 23, 59), quelle="google-phone-1", lat=52.1)
    await einrichten(hass)
    antwort = await dienst(hass, "punkte", zeitraum="tag", datum="2026-11-22")
    assert antwort["ok"] is True and antwort["anzahl"] == 2501 and antwort["datum"] == "2026-11-22"
    assert antwort["quellen"] == {"Dawarich": 2500, "google-phone-1": 1}
    assert antwort["quellen_namen"] == ["Dawarich", "google-phone-1"] and antwort["punkte"][-1][3] == 1
    assert antwort["von"] == "2026-11-22T00:00:00+01:00" and antwort["bis"] == "2026-11-23T00:00:00+01:00"
    assert antwort["tracker"] == TRACKER and antwort["dawarich_url"] == "http://dawarich.example:3000"
    assert antwort["ist_heute"] is False and API_SCHLUESSEL not in json.dumps(antwort)
    zukunft = await dienst(hass, "punkte", datum="2030-01-01")
    assert zukunft["datum"] == "2026-11-23" and zukunft["ist_heute"] is True
    kurz = await dienst(hass, "punkte", zeitraum="24h", nur_zusammenfassung=True, rohdaten=True)
    assert kurz["zeitraum"] == "24h" and "punkte" not in kurz and kurz["letzter"].startswith("2026-11-22T23:59")
    assert kurz["roh"]["tracker_id"] in ("Dawarich", "google-phone-1")


async def test_ohne_dawarich_integration(hass: ha_attrappe.FakeHass) -> None:
    hass.config_entries.liste.clear()
    await einrichten(hass)
    antwort = await dienst(hass, "punkte")
    assert antwort["ok"] is False and antwort["fehler"] == "Die Dawarich-Integration ist nicht eingerichtet."
    await dienst(hass, "pruefen")
    p = {x["schluessel"]: x for x in zustand(hass).attributes["pruefungen"]}
    assert p["erreichbar"]["text"] == "Die Dawarich-Integration ist nicht eingerichtet."


async def test_zaehler_uebersteht_neustart_und_beginnt_um_mitternacht_neu(
    hass: ha_attrappe.FakeHass, server: DawarichServer
) -> None:
    alt = ha_attrappe.State("sensor.dawarich_ha_positionen_heute", "308", {"tag": "2026-11-23", "ungenau": 5})
    ha_attrappe.RestoreDaten.last_states = {"sensor.dawarich_ha_positionen_heute": ha_attrappe.StoredState(alt)}
    await einrichten(hass)
    z = zustand(hass, "sensor.dawarich_ha_positionen_heute")
    assert z.state == "308" and z.attributes == {"tag": "2026-11-23", "ungenau": 5}
    hass.zustand_aendern(TRACKER, "not_home", {"latitude": 52.0, "longitude": 10.0, "gps_accuracy": 150})
    hass.zustand_aendern(TRACKER, "not_home", {"gps_accuracy": 10})  # ohne Koordinaten: zählt nicht
    z = zustand(hass, "sensor.dawarich_ha_positionen_heute")
    assert z.state == "309" and z.attributes["ungenau"] == 6
    await hass.uhrzeit(0, 0)  # Mitternacht (nächster Tag)
    ha_attrappe.UHR.stellen(ortszeit(24, 0, 0))
    for h, m, aktion in list(hass.zeitplan):
        if (h, m) == (0, 0):
            aktion(ha_attrappe.UHR.now())
    z = zustand(hass, "sensor.dawarich_ha_positionen_heute")
    assert z.state == "0" and z.attributes == {"tag": "2026-11-24", "ungenau": 0}


async def test_zaehler_vom_vortag_wird_nicht_uebernommen(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    alt = ha_attrappe.State("sensor.dawarich_ha_positionen_heute", "120", {"tag": "2026-11-22", "ungenau": 1})
    ha_attrappe.RestoreDaten.last_states = {"sensor.dawarich_ha_positionen_heute": ha_attrappe.StoredState(alt)}
    await einrichten(hass)
    assert zustand(hass, "sensor.dawarich_ha_positionen_heute").state == "0"


async def test_pyscript_fassung_blockiert(hass: ha_attrappe.FakeHass) -> None:
    from custom_components import dawarich_karte  # noqa: PLC0415

    hass.services.vorhanden.add(("pyscript", "dawarich_punkte"))
    await dawarich_karte.async_setup(hass, {})
    try:
        await dawarich_karte.async_setup_entry(hass, ha_attrappe.ConfigEntry(hass, {}))
    except ha_attrappe.ConfigEntryNotReady:
        return
    raise AssertionError("ConfigEntryNotReady erwartet")


async def test_entladen(hass: ha_attrappe.FakeHass, server: DawarichServer) -> None:
    entry = await einrichten(hass)
    await entry.entladen()
    assert hass.zeitplan == [] and hass.spaeter == [] and all(not v for v in hass.beobachter.values())
    assert AKKU  # genutzt in conftest
