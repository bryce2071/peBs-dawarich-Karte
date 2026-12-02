"""Kern der Dawarich-Karte und Prüfung: Punkte für die Karte, Selbstprüfung Handy → HA → Dawarich.

Ablauf wie in der früheren Pyscript-Fassung (pyscript/dawarich.py):
- Dienst ``dawarich_karte.punkte``: Punkte aus Dawarich für einen Tag (ohne Datum: heute) oder die letzten 24 Stunden.
- Selbstprüfung alle 5 Minuten, 90 s nach dem Start, sofort bei einem Sendefehler der Dawarich-Integration und per
  Dienst ``dawarich_karte.pruefen``. Ergebnis in ``sensor.dawarich_pruefung`` und ``binary_sensor.dawarich_problem_*``.
- Adresse und API-Schlüssel kommen zur Laufzeit aus der Dawarich-Integration (nirgends kopiert oder ausgegeben).
- Was HA heute an Dawarich weitergibt, zählt ``sensor.dawarich_ha_positionen_heute`` (Teil dieser Integration).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_change
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from . import api, logik
from .const import (
    DAWARICH_DOMAIN,
    LETZTER_PUNKT_TAGE,
    OPT_AKKU,
    OPT_EINTRAG,
    OPT_SENDER,
    OPT_TRACKER,
    PRUEFEN_MINUTEN,
    PRUEFEN_START_S,
    PRUEFUNGEN,
    REIHE,
    SENDER_STANDARD,
    SIGNAL_AKTUALISIERT,
    STATUS_ICON,
    STATUS_TEXT,
    UMGEBUNG_BUDGET_S,
    UMGEBUNG_GUELTIG_S,
    UMGEBUNG_LEER_S,
    UMGEBUNG_MAX_ABFRAGEN,
    VERSION_SENSOR,
)

_LOGGER = logging.getLogger(__name__)


def _zahl_ok(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _wahr(wert: Any) -> bool:
    if isinstance(wert, bool):
        return wert
    return str(wert).strip().lower() in ("true", "1", "on", "ja", "yes")


class DawarichKern:
    """Liefert die Punkte für die Karte und prüft regelmäßig den Weg Handy → HA → Dawarich."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        opt = {**dict(entry.data or {}), **dict(entry.options or {})}
        self.eintrag_id = str(opt.get(OPT_EINTRAG) or "").strip()
        self.tracker = str(opt.get(OPT_TRACKER) or "").strip() or str(self._dawarich_daten().get("device") or "")
        self.akku = str(opt.get(OPT_AKKU) or "").strip()
        self.sender = str(opt.get(OPT_SENDER) or "").strip() or SENDER_STANDARD
        # Zähler der Positionen, die HA heute weitergegeben hat (führt der Sensor, siehe sensor.py)
        self.zaehler: dict[str, Any] = {"tag": "", "anzahl": 0, "ungenau": 0}
        # Ergebnis der letzten Prüfung (für die Sensoren)
        self.ergebnis: dict[str, Any] = {}
        self._lauf = asyncio.Lock()
        # Namen für Orte ohne Namen (Umgebung über den Geocoder von Dawarich): Schlüssel → (gemerkt um, Ergebnis)
        self._umgebung: dict[tuple[float, float], tuple[float, dict[str, Any] | None]] = {}
        self._umgebung_protokoll: list[dict[str, Any]] = []  # letzte Abfragen (für rohdaten bei der Fehlersuche)
        self._abmelden: list[Callable[[], None]] = []
        self._start_timer: Callable[[], None] | None = None

    # ------------------------------------------------------------ Dawarich-Integration

    def _dawarich_eintrag(self) -> Any:
        """Gewählter Eintrag der Dawarich-Integration, sonst der erste."""
        eintraege = self.hass.config_entries.async_entries(DAWARICH_DOMAIN)
        if self.eintrag_id:
            for e in eintraege:
                if e.entry_id == self.eintrag_id:
                    return e
        return eintraege[0] if eintraege else None

    def _dawarich_daten(self) -> dict[str, Any]:
        e = self._dawarich_eintrag()
        return dict(e.data) if e is not None else {}

    def _zugang(self) -> dict[str, Any] | None:
        """Adresse und API-Schlüssel aus der Dawarich-Integration (nur zur Laufzeit, nie gespeichert)."""
        e = self._dawarich_eintrag()
        if e is None:
            return None
        return logik.zugang_aus(dict(e.data))

    # ------------------------------------------------------------ Start und Ende

    async def async_start(self) -> None:
        self._abmelden.append(async_track_time_change(self.hass, self._regelmaessig, minute=PRUEFEN_MINUTEN, second=0))
        self._abmelden.append(async_track_state_change_event(self.hass, [self.sender], self._sender_geaendert))
        self._abmelden.append(async_at_started(self.hass, self._gestartet))

    @callback
    def async_stop(self) -> None:
        while self._abmelden:
            self._abmelden.pop()()
        if self._start_timer is not None:
            self._start_timer()
            self._start_timer = None

    @callback
    def _gestartet(self, _hass: HomeAssistant | None = None) -> None:
        # Integration und Tracker erst laden lassen, sonst meldet die erste Prüfung Unsinn
        self._start_timer = async_call_later(self.hass, PRUEFEN_START_S, self._nach_start)

    async def _nach_start(self, _jetzt: datetime | None = None) -> None:
        self._start_timer = None
        await self.async_pruefen()

    async def _regelmaessig(self, _jetzt: datetime | None = None) -> None:
        await self.async_pruefen()

    @callback
    def _sender_geaendert(self, event: Event) -> None:
        neu = event.data.get("new_state")
        alt = event.data.get("old_state")
        if neu is None or neu.state != "error" or (alt is not None and alt.state == "error"):
            return
        self.entry.async_create_background_task(self.hass, self.async_pruefen(), "dawarich_karte_pruefen")

    # ------------------------------------------------------------ Dienste

    async def async_dienst(self, name: str, daten: dict[str, Any]) -> dict[str, Any] | None:
        if name == "punkte":
            return await self.async_punkte(daten)
        if name == "pruefen":
            return await self.async_pruefen()
        if name == "zeitachse":
            return await self.async_zeitachse(daten)
        return {"ok": False, "fehler": "Unbekannter Dienst: " + name}

    @staticmethod
    def _zeitraum(d: dict[str, Any]) -> dict[str, Any]:
        """Ein Kalendertag (ohne Datum oder in der Zukunft: heute) oder die letzten 24 Stunden."""
        jetzt = dt_util.now()
        heute = jetzt.date()
        tag = None
        if str(d.get("zeitraum") or "tag") == "24h":
            von = jetzt - timedelta(hours=24)
            bis = jetzt
        else:
            datum = d.get("datum")
            tag = dt_util.parse_date(str(datum)) if datum else None
            if tag is None or tag > heute:
                tag = heute
            von = dt_util.start_of_local_day(tag)
            bis = dt_util.start_of_local_day(tag + timedelta(days=1))
        return {
            "jetzt": jetzt,
            "tag": tag,
            "von": von,
            "bis": bis,
            # für heute bis jetzt (+5 min), für frühere Tage bis 23:59:59
            "abfrage_bis": min(bis - timedelta(seconds=1), jetzt + timedelta(minutes=5)),
            "antwort": {
                "ok": False,
                "zeitraum": "24h" if tag is None else "tag",
                "datum": tag.isoformat() if tag is not None else None,
                "heute": heute.isoformat(),
                "ist_heute": tag == heute,
                "von": von.isoformat(),
                "bis": bis.isoformat(),
                "jetzt": jetzt.isoformat(),
            },
        }

    async def async_punkte(self, d: dict[str, Any]) -> dict[str, Any]:
        """Punkte aus Dawarich für einen Tag (ohne Datum: heute) oder die letzten 24 Stunden."""
        z = self._zeitraum(d)
        von = z["von"]
        abfrage_bis = z["abfrage_bis"]
        antwort: dict[str, Any] = {
            **z["antwort"],
            "anzahl": 0,
            "punkte": [],
            "dawarich_url": None,
            "tracker": self.tracker,
            "fehler": None,
        }
        zug = self._zugang()
        if zug is None:
            antwort["fehler"] = "Die Dawarich-Integration ist nicht eingerichtet."
            return antwort
        antwort["dawarich_url"] = zug["url"]
        antwort["ha_quelle"] = zug["quelle"]
        erg = await api.punkte_holen(self.hass, zug, von.isoformat(), abfrage_bis.isoformat())
        antwort["punkte"] = erg["punkte"]
        antwort["anzahl"] = len(erg["punkte"])
        antwort["quellen"] = erg.get("quellen") or {}
        antwort["quellen_namen"] = erg.get("quellen_namen") or []
        antwort["ok"] = erg["fehler"] is None
        if erg["fehler"] is not None:
            antwort["fehler"] = logik.fehlertext(erg)
        if _wahr(d.get("rohdaten", False)):
            antwort["roh"] = erg.get("roh")
        if _wahr(d.get("nur_zusammenfassung", False)):
            pk = antwort.pop("punkte")
            antwort["erster"] = dt_util.as_local(dt_util.utc_from_timestamp(pk[0][2])).isoformat() if pk else None
            antwort["letzter"] = dt_util.as_local(dt_util.utc_from_timestamp(pk[-1][2])).isoformat() if pk else None
        return antwort

    def _zonen(self) -> list[dict[str, Any]]:
        """Zonen aus HA (Name, Mitte, Radius, Symbol) – damit heißen Besuche wie die eigenen Orte."""
        zonen = []
        for st in self.hass.states.async_all("zone"):
            a = st.attributes
            lat, lon, radius = a.get("latitude"), a.get("longitude"), a.get("radius")
            if not (_zahl_ok(lat) and _zahl_ok(lon) and _zahl_ok(radius)):
                continue
            zonen.append(
                {
                    "entity_id": st.entity_id,
                    "name": str(a.get("friendly_name") or st.entity_id.split(".", 1)[1]),
                    "lat": float(lat),
                    "lon": float(lon),
                    "radius": float(radius),
                    "icon": a.get("icon"),
                }
            )
        return zonen

    def _position(self) -> tuple[float, float] | None:
        """Aktuelle Position des Handys laut HA (für „läuft noch“ beim letzten Besuch)."""
        st = self._zustand(self.tracker)
        if st is None:
            return None
        lat, lon = st.attributes.get("latitude"), st.attributes.get("longitude")
        return (float(lat), float(lon)) if _zahl_ok(lat) and _zahl_ok(lon) else None

    async def _umgebung_holen(
        self, zug: dict[str, Any], orte: list[tuple[float, float]], neu_fragen: bool = False
    ) -> dict[tuple[float, float], dict[str, Any]]:
        """Namen für Orte ohne Namen aus der Umgebung (Geocoder von Dawarich), gemerkt für die nächsten Aufrufe.

        neu_fragen: Orte, für die zuletzt nichts gefunden wurde, sofort neu abfragen (rohdaten, Fehlersuche).
        """
        beginn = time.monotonic()
        if len(self._umgebung) > 2000:
            self._umgebung.clear()
        ergebnis: dict[tuple[float, float], dict[str, Any]] = {}
        neu = 0
        for lat, lon in orte:
            schluessel = logik.umgebung_schluessel(lat, lon)
            gemerkt = self._umgebung.get(schluessel)
            if gemerkt is not None and (gemerkt[1] or not neu_fragen):
                alter = time.monotonic() - gemerkt[0]
                if alter < (UMGEBUNG_GUELTIG_S if gemerkt[1] else UMGEBUNG_LEER_S):
                    if gemerkt[1]:
                        ergebnis[schluessel] = gemerkt[1]
                    continue
            if neu >= UMGEBUNG_MAX_ABFRAGEN or time.monotonic() - beginn > UMGEBUNG_BUDGET_S:
                continue  # beim nächsten Laden
            neu += 1
            antwort = await api.umgebung_holen(self.hass, zug, lat, lon)
            ort = logik.ort_aus_umgebung(antwort["daten"], lat, lon) if antwort["fehler"] is None else None
            self._umgebung[schluessel] = (time.monotonic(), ort)
            self._umgebung_protokoll = [
                logik.umgebung_protokoll(lat, lon, antwort, ort),
                *self._umgebung_protokoll[:19],
            ]
            if ort:
                ergebnis[schluessel] = ort
        return ergebnis

    async def async_zeitachse(self, d: dict[str, Any]) -> dict[str, Any]:
        """Besuche und Fahrten aus Dawarich für einen Tag (ohne Datum: heute) oder die letzten 24 Stunden.

        Wie die Tagesansicht der Google-Zeitachse: Orte (mit HA-Zone oder Adresse) und dazwischen die Fahrten.
        Die Adressen kommen aus /api/v1/visits (die Zeitachse von Dawarich liefert nur Name, Stadt und Land).
        """
        z = self._zeitraum(d)
        von, bis, jetzt = z["von"], z["bis"], z["jetzt"]
        antwort: dict[str, Any] = {
            **z["antwort"],
            "eintraege": [],
            "zusammenfassung": {"km": 0, "fahrzeit_min": 0, "besuche": 0, "orte": 0, "modi": {}},
            "dawarich_url": None,
            "fehler": None,
        }
        zug = self._zugang()
        if zug is None:
            antwort["fehler"] = "Die Dawarich-Integration ist nicht eingerichtet."
            return antwort
        antwort["dawarich_url"] = zug["url"]
        erg = await api.zeitachse_holen(self.hass, zug, von.isoformat(), z["abfrage_bis"].isoformat())
        if erg["fehler"] is not None:
            antwort["fehler"] = (
                "Diese Dawarich-Version kennt die Zeitachse noch nicht (bitte Dawarich aktualisieren)"
                if erg["status"] == 404
                else logik.fehlertext(erg)
            )
            return antwort
        # Adressen: ab dem frühesten Besuch (der erste kann am Vortag begonnen haben)
        besuche: Any = []
        erster = logik.erster_besuch(erg["daten"], von)
        if erster is not None:
            b = await api.besuche_holen(self.hass, zug, erster.isoformat(), z["abfrage_bis"].isoformat())
            besuche = b["daten"] if b["fehler"] is None else []
            if b["fehler"] is not None:
                antwort["hinweis"] = "Adressen fehlen (" + logik.fehlertext(b) + ")"
        zonen = self._zonen()
        try:
            umgebung = await self._umgebung_holen(
                zug, logik.orte_ohne_namen(erg["daten"], von, bis, zonen), _wahr(d.get("rohdaten", False))
            )
            antwort.update(
                logik.zeitachse_aufbereiten(erg["daten"], besuche, von, bis, jetzt, zonen, self._position(), umgebung)
            )
        except Exception:  # noqa: BLE001 – unerwartete Antwort: Fehler in der Liste statt Ausnahme im Dienst
            _LOGGER.exception("Zeitachse aus Dawarich nicht lesbar")
            antwort["fehler"] = "Die Antwort von Dawarich ließ sich nicht lesen (Einzelheiten im Protokoll)"
            return antwort
        antwort["ok"] = True
        if _wahr(d.get("rohdaten", False)):
            antwort["roh"] = {
                "zeitachse": erg["daten"],
                "besuche": besuche,
                "umgebung": self._umgebung_protokoll,
            }
        return antwort

    # ------------------------------------------------------------ Selbstprüfung

    def _zustand(self, eid: str) -> Any:
        return self.hass.states.get(eid) if eid else None

    async def async_pruefen(self) -> dict[str, Any]:
        """Prüft Handy → HA → Dawarich und aktualisiert die Prüf-Sensoren. Läuft schon eine Prüfung, entfällt diese."""
        if self._lauf.locked():
            return {"ok": False, "fehler": "Es läuft schon eine Prüfung."}
        async with self._lauf:
            try:
                return await self._pruefen()
            except Exception as err:  # noqa: BLE001 – die nächste Prüfung soll wieder laufen
                _LOGGER.exception("Dawarich-Prüfung fehlgeschlagen")
                return {"ok": False, "fehler": str(err)[:200]}

    async def _pruefen(self) -> dict[str, Any]:
        jetzt = dt_util.now()
        heute = str(jetzt.date())
        heute0 = dt_util.start_of_local_day()
        p: dict[str, tuple[str, str]] = {}

        # Zähler: was HA heute an Dawarich weitergegeben hat
        ha_heute = None
        ungenau = 0
        if self.zaehler.get("tag") == heute:
            ha_heute = int(self.zaehler.get("anzahl") or 0)
            ungenau = int(self.zaehler.get("ungenau") or 0)

        # 1) Handy → HA, GPS
        st = self._zustand(self.tracker)
        tracker = (
            {
                "state": st.state,
                "attrs": dict(st.attributes),
                "last_updated": st.last_updated,
                "last_reported": st.last_reported,
            }
            if st is not None
            else None
        )
        ak = self._zustand(self.akku)
        akku = {"state": ak.state, "last_reported": ak.last_reported} if ak is not None else None
        p["handy"], p["gps"], ha_letzte = logik.handy_und_gps(tracker, akku, ha_heute, ungenau, jetzt)

        # 2) HA → Dawarich (Ergebnis der letzten Übertragung durch die Integration)
        se = self._zustand(self.sender)
        sender = {"state": se.state, "last_changed": se.last_changed} if se is not None else None
        p["senden"] = logik.senden(sender, ha_letzte, jetzt)

        # 3) Dawarich erreichbar, 4) gespeichert
        zug = self._zugang()
        version = None
        anzahl_heute = None
        quellen: dict[str, int] = {}
        dw_letzte = None
        if zug is None:
            p["erreichbar"] = ("fehler", "Die Dawarich-Integration ist nicht eingerichtet.")
            p["gespeichert"] = ("fehler", "Ohne Integration nicht prüfbar.")
        else:
            h = await api.health(self.hass, zug)
            if not h["ok"]:
                p["erreichbar"] = ("fehler", "Dawarich antwortet nicht (" + str(h["fehler"]) + ").")
                p["gespeichert"] = ("fehler", "Nicht prüfbar, solange Dawarich nicht antwortet.")
            else:
                version = h.get("version")
                if not version:
                    v = self.hass.states.get(VERSION_SENSOR)
                    version = v.state if v is not None and v.state not in ("unknown", "unavailable") else None
                p["erreichbar"] = ("ok", "Dawarich " + ((str(version) + " ") if version else "") + "antwortet.")
                bis = (jetzt + timedelta(minutes=5)).isoformat()
                q = await api.punkte_holen(self.hass, zug, heute0.isoformat(), bis)
                if q["fehler"] is not None:
                    p["gespeichert"] = ("fehler", logik.fehlertext(q) + ".")
                else:
                    anzahl_heute = len(q["punkte"])
                    quellen = q.get("quellen") or {}
                    letzter = q["punkte"][-1] if q["punkte"] else None
                    if letzter is None:
                        q2 = await api.punkte_holen(
                            self.hass, zug, (jetzt - timedelta(days=LETZTER_PUNKT_TAGE)).isoformat(), bis, "desc", 1, 1
                        )
                        if q2["fehler"] is None and q2["punkte"]:
                            letzter = q2["punkte"][0]
                    if letzter is not None:
                        dw_letzte = dt_util.utc_from_timestamp(letzter[2])
                    p["gespeichert"] = logik.gespeichert(
                        sender, ha_letzte, dw_letzte, anzahl_heute, quellen, zug["quelle"], ha_heute, jetzt
                    )

        gesamt, meldung = logik.gesamt(p)
        vorher = self.ergebnis
        self.ergebnis = {
            "status": {
                "wert": STATUS_TEXT[gesamt],
                "icon": STATUS_ICON[gesamt],
                "attribute": {
                    "stufe": gesamt,
                    "meldung": meldung,
                    "pruefungen": [
                        {"schluessel": k, "name": PRUEFUNGEN[k][1], "stufe": p[k][0], "text": p[k][1]} for k in REIHE
                    ],
                    "geprueft": jetzt.isoformat(),
                    "punkte_heute": anzahl_heute,
                    "ha_positionen_heute": ha_heute,
                    "quellen_heute": quellen,
                    "letzter_punkt": dw_letzte.isoformat() if dw_letzte is not None else None,
                    "letzte_position_ha": ha_letzte.isoformat() if ha_letzte is not None else None,
                    "dawarich_version": version,
                    "dawarich_url": zug["url"] if zug is not None else None,
                },
            },
            "pruefungen": {k: {"an": p[k][0] != "ok", "stufe": p[k][0], "text": p[k][1]} for k in REIHE},
            # wie früher: ohne neues Ergebnis bleibt der letzte Wert stehen
            "punkte_heute": anzahl_heute if anzahl_heute is not None else vorher.get("punkte_heute"),
            "letzter_punkt": dw_letzte if dw_letzte is not None else vorher.get("letzter_punkt"),
        }
        async_dispatcher_send(self.hass, SIGNAL_AKTUALISIERT)
        return {"ok": True, "stufe": gesamt, "meldung": meldung}
