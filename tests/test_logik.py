"""Regeln der Prüfung und Umwandlung der Punkte (reine Logik)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import ha_attrappe
from conftest import ortszeit

from custom_components.dawarich_karte import logik

JETZT = ortszeit(23, 12)


def tracker(vor_min: float, **attrs: object) -> dict:
    zeit = JETZT - timedelta(minutes=vor_min)
    basis = {"latitude": 52.0, "longitude": 10.0, "gps_accuracy": 10, "source_type": "gps", "in_zones": []}
    basis.update(attrs)
    return {"state": "not_home", "attrs": basis, "last_updated": zeit, "last_reported": zeit}


def test_texte() -> None:
    assert logik.dauer(0.2) == "1 min" and logik.dauer(59) == "59 min"
    assert logik.dauer(61) == "1 h 01 min" and logik.dauer(120) == "2 h" and logik.dauer(60 * 30) == "1 Tag"
    assert logik.dauer(60 * 72) == "3 Tagen" and logik.vor(0.5) == "gerade eben" and logik.vor(5) == "vor 5 min"
    assert logik.uhr(None, JETZT) == "–" and logik.uhr(ortszeit(23, 8, 5), JETZT) == "08:05"
    assert (
        logik.uhr(ortszeit(22, 23, 0), JETZT) == "gestern 23:00" and logik.uhr(ortszeit(20, 7), JETZT) == "20.11. 07:00"
    )


def test_handy_regeln() -> None:
    ok, gps, letzte = logik.handy_und_gps(tracker(10), None, None, 0, JETZT)
    assert ok[0] == "ok" and gps == ("ok", "Letzte Position auf ±10 m genau.") and letzte is not None
    hinweis, _, _ = logik.handy_und_gps(tracker(90), None, None, 0, JETZT)
    assert hinweis == ("hinweis", "Seit 1 h 30 min keine neue Position (unterwegs).")
    zone, _, _ = logik.handy_und_gps(tracker(300, in_zones=["zone.home"]), None, None, 0, JETZT)
    assert zone[0] == "hinweis" and "vermutlich Ruhezustand" in zone[1]
    online = {"state": "70", "last_reported": JETZT - timedelta(minutes=20)}
    fehler, _, _ = logik.handy_und_gps(tracker(150), online, None, 0, JETZT)
    assert fehler[0] == "fehler" and "Das Handy ist online" in fehler[1]
    aus, _, _ = logik.handy_und_gps(tracker(150), None, None, 0, JETZT)
    assert aus == ("fehler", "Das Handy meldet sich seit 2 h 30 min nicht (aus, ohne Netz oder HA-App beendet).")
    weg = logik.handy_und_gps(
        {"state": "unavailable", "attrs": {}, "last_updated": JETZT, "last_reported": JETZT}, None, None, 0, JETZT
    )
    assert weg[0][0] == "fehler" and weg[2] is None


def test_gps_regeln() -> None:
    def gps(**a: object) -> tuple[str, str]:
        return logik.handy_und_gps(tracker(5, **a), None, 40, 3, JETZT)[1]

    assert gps(gps_accuracy=80)[0] == "ok" and "grob" in gps(gps_accuracy=80)[1]
    assert gps(gps_accuracy=300)[0] == "hinweis" and gps(gps_accuracy=900)[0] == "fehler"
    assert gps(source_type="router")[0] == "fehler"
    assert gps(gps_accuracy=None)[1].startswith("Genauigkeit unbekannt.")
    assert gps()[1].endswith("Heute 3 von 40 Positionen ungenauer als 100 m.")


def test_senden_regeln() -> None:
    start = JETZT - timedelta(minutes=30)
    assert logik.senden(None, None, JETZT)[0] == "fehler"
    assert logik.senden({"state": "error", "last_changed": start}, None, JETZT)[0] == "fehler"
    assert logik.senden({"state": "success", "last_changed": start}, None, JETZT)[0] == "ok"
    unbekannt = {"state": "unknown", "last_changed": start}
    assert logik.senden(unbekannt, start + timedelta(minutes=1), JETZT)[0] == "ok"  # kurz nach dem Start
    assert logik.senden(unbekannt, start + timedelta(minutes=10), JETZT)[0] == "fehler"


def test_gesamt() -> None:
    p = {k: ("ok", "gut") for k in ("handy", "gps", "senden", "erreichbar", "gespeichert")}
    assert logik.gesamt(p) == ("ok", "Alles in Ordnung")
    p["gps"] = ("hinweis", "grob")
    p["gespeichert"] = ("hinweis", "fehlt was")
    assert logik.gesamt(p) == ("hinweis", "GPS: grob")


def test_punkte_lesen() -> None:
    ts = int(datetime(2026, 11, 23, 8, tzinfo=UTC).timestamp())
    assert logik.punkt({"latitude": "52.1234567", "longitude": "10.5", "timestamp": ts}) == [52.123457, 10.5, ts]
    assert logik.punkt({"lonlat": "POINT (10.5 52.1)", "timestamp": str(ts)}) == [52.1, 10.5, ts]
    assert logik.punkt({"lat": 1, "lon": 2, "timestamp": "2026-11-23T08:00:00Z"}) == [1.0, 2.0, ts]
    assert logik.punkt({"latitude": "x", "longitude": 1, "timestamp": ts}) is None
    assert logik.punkt({"latitude": 1, "longitude": 1, "timestamp": None}) is None
    s = logik.Sammler()
    s.seite(
        [
            {"latitude": 1, "longitude": 1, "timestamp": 3, "tracker_id": "A"},
            {"latitude": 1, "longitude": 1, "timestamp": 1},
            {"latitude": 1, "longitude": 1, "timestamp": 2, "tracker_id": "A"},
        ]
    )
    e = s.ergebnis()
    assert [p[2] for p in e["punkte"]] == [1, 2, 3] and e["quellen"] == {"A": 2, "ohne Kennung": 1}
    assert e["quellen_namen"] == ["A", "ohne Kennung"] and e["punkte"][0][3] == 1


def test_zugang() -> None:
    z = logik.zugang_aus({"host": "https://nas.example:3000/", "ssl": True, "verify_ssl": False, "api_key": "k"})
    assert z == {"url": "https://nas.example:3000", "key": "k", "verify": False, "quelle": "Dawarich"}
    assert logik.zugang_aus({"host": "nas.example:3000", "name": "Mein HA"})["quelle"] == "Mein HA"
    assert ha_attrappe  # Attrappen sind geladen
