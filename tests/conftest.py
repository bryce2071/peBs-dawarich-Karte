"""Gemeinsame Hilfen: Attrappen laden, Home Assistant mit Handy, Dawarich-Integration und Dawarich-Server aufbauen."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import inspect
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ha_attrappe  # noqa: E402

ha_attrappe.installieren()
os.environ["TZ"] = "Europe/Berlin"
time.tzset()

TRACKER = "device_tracker.handy"
AKKU = "sensor.handy_battery_level"
SENDER = "sensor.dawarich_tracker"
API_SCHLUESSEL = "geheimer-api-schluessel-123"
HEIM = (52.0, 10.0)


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> bool | None:
    """async-Tests ohne Zusatzpaket: jeweils in einer eigenen Ereignisschleife ausführen."""
    if inspect.iscoroutinefunction(pyfuncitem.obj):
        argumente = {name: pyfuncitem.funcargs[name] for name in pyfuncitem._fixtureinfo.argnames}
        asyncio.run(pyfuncitem.obj(**argumente))
        return True
    return None


def ortszeit(tag: int, stunde: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, tag, stunde, minute, tzinfo=ha_attrappe.ZEITZONE)


class DawarichServer:
    """Nachbau von Dawarich: /api/v1/health und /api/v1/points (seitenweise, X-Total-Pages)."""

    def __init__(self) -> None:
        self.punkte: list[dict[str, Any]] = []
        self.erreichbar = True
        self.status_punkte = 200
        self.version = "1.23.0"
        # /api/v1/timeline (Tage mit Besuchen und Fahrten) und /api/v1/visits (Besuche mit Adresse)
        self.tage: list[dict[str, Any]] = []
        self.besuche: list[dict[str, Any]] = []
        self.status_zeitachse = 200
        self.status_besuche = 200
        # /api/v1/places/nearby (Geocoder von Dawarich): (lat, lon auf 4 Stellen) → Orte
        self.umgebung: dict[tuple[float, float], list[dict[str, Any]]] = {}
        self.status_umgebung = 200

    def punkt(self, wann: datetime, quelle: str = "Dawarich", lat: float = HEIM[0], lon: float = HEIM[1]) -> None:
        self.punkte.append(
            {
                "id": len(self.punkte) + 1,
                "latitude": str(lat),
                "longitude": str(lon),
                "timestamp": int(wann.timestamp()),
                "tracker_id": quelle,
            }
        )

    def __call__(self, url: str, params: dict[str, Any], headers: dict[str, str]) -> Any:
        if not self.erreichbar:
            return ha_attrappe.ClientConnectorError("weg")
        pfad = urlparse(url).path
        if pfad == "/api/v1/health":
            return (200, '{"status": "ok"}', {"X-Dawarich-Version": self.version})
        if pfad == "/api/v1/points":
            if headers.get("Authorization") != "Bearer " + API_SCHLUESSEL:
                return (401, '{"error": "unauthorized"}', {})
            if self.status_punkte != 200:
                return (self.status_punkte, "{}", {})
            von = datetime.fromisoformat(params["start_at"]).timestamp()
            bis = datetime.fromisoformat(params["end_at"]).timestamp()
            treffer = sorted(
                [p for p in self.punkte if von <= p["timestamp"] <= bis],
                key=lambda p: p["timestamp"],
                reverse=params.get("order") == "desc",
            )
            pro = int(params["per_page"])
            seite = int(params["page"])
            seiten = max(1, -(-len(treffer) // pro))
            return (200, json.dumps(treffer[(seite - 1) * pro : seite * pro]), {"X-Total-Pages": str(seiten)})
        if pfad == "/api/v1/places/nearby":
            if headers.get("Authorization") != "Bearer " + API_SCHLUESSEL:
                return (401, '{"error": "unauthorized"}', {})
            if self.status_umgebung != 200:
                return (self.status_umgebung, "{}", {})
            ort = (round(float(params["latitude"]), 4), round(float(params["longitude"]), 4))
            return (200, json.dumps({"places": self.umgebung.get(ort, [])}), {})
        if pfad in ("/api/v1/timeline", "/api/v1/visits"):
            if headers.get("Authorization") != "Bearer " + API_SCHLUESSEL:
                return (401, '{"error": "unauthorized"}', {})
            if pfad == "/api/v1/timeline":
                if self.status_zeitachse != 200:
                    return (self.status_zeitachse, "{}", {})
                return (200, json.dumps({"days": self.tage}), {})
            if self.status_besuche != 200:
                return (self.status_besuche, "{}", {})
            von = datetime.fromisoformat(params["start_at"])
            bis = datetime.fromisoformat(params["end_at"])
            treffer = [b for b in self.besuche if von <= datetime.fromisoformat(b["started_at"]) <= bis]
            return (200, json.dumps(treffer), {})
        return (404, "{}", {})


@pytest.fixture(autouse=True)
def _zuruecksetzen() -> None:
    ha_attrappe.UHR.stellen(ortszeit(23, 9))
    ha_attrappe.SITZUNG.aufrufe.clear()
    ha_attrappe.SITZUNG.antworten.clear()
    ha_attrappe.SITZUNG.beantworter = None
    ha_attrappe.RestoreDaten.last_states = {}


@pytest.fixture
def server() -> DawarichServer:
    s = DawarichServer()
    ha_attrappe.SITZUNG.beantworter = s
    return s


def tracker_setzen(
    hass: ha_attrappe.FakeHass,
    *,
    vor_min: float = 2,
    genau: float = 12,
    zonen: list[str] | None = None,
    quelle: str = "gps",
    koordinaten: bool = True,
) -> None:
    zeit = ha_attrappe.UHR.utcnow() - timedelta(minutes=vor_min)
    attrs: dict[str, Any] = {"gps_accuracy": genau, "source_type": quelle, "in_zones": zonen or []}
    if koordinaten:
        attrs.update(latitude=HEIM[0], longitude=HEIM[1])
    hass.states._werte[TRACKER] = ha_attrappe.State(TRACKER, "home" if zonen else "not_home", attrs, zeit, zeit, zeit)


@pytest.fixture
def hass(tmp_path: Path) -> ha_attrappe.FakeHass:
    h = ha_attrappe.FakeHass(str(tmp_path))
    h.config_entries.liste.append(
        SimpleNamespace(
            domain="dawarich",
            entry_id="dw1",
            title="Dawarich",
            data={
                "host": "dawarich.example:3000",
                "api_key": API_SCHLUESSEL,
                "ssl": False,
                "verify_ssl": True,
                "name": "Dawarich",
                "device": TRACKER,
            },
        )
    )
    tracker_setzen(h)
    jetzt = ha_attrappe.UHR.utcnow()
    h.states._werte[AKKU] = ha_attrappe.State(AKKU, "80", {}, jetzt, jetzt, jetzt)
    start = jetzt - timedelta(hours=3)
    h.states._werte[SENDER] = ha_attrappe.State(SENDER, "success", {}, start, start, start)
    return h


async def einrichten(hass: ha_attrappe.FakeHass, **optionen: Any) -> ha_attrappe.ConfigEntry:
    from custom_components import dawarich_karte  # noqa: PLC0415

    if not hass.services.registriert:
        assert await dawarich_karte.async_setup(hass, {}) is True
    entry = ha_attrappe.ConfigEntry(hass, {"tracker": TRACKER, "akku": AKKU, "sender": SENDER, **optionen})
    hass.config_entries.liste.append(entry)
    assert await dawarich_karte.async_setup_entry(hass, entry) is True
    entry.state = ha_attrappe.ConfigEntryState.LOADED
    return entry


async def dienst(hass: ha_attrappe.FakeHass, dienstname: str, /, **daten: Any) -> Any:
    return await hass.services.async_call("dawarich_karte", dienstname, daten, blocking=True, return_response=True)


def zustand(hass: ha_attrappe.FakeHass, entity_id: str = "sensor.dawarich_pruefung") -> ha_attrappe.State:
    z = hass.states.get(entity_id)
    assert z is not None, entity_id
    return z
