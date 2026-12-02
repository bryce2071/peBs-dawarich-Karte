"""Abfragen bei Dawarich (asynchron über die HTTP-Sitzung von Home Assistant).

Geben nie eine Ausnahme weiter: Fehler stehen im Ergebnis (``fehler``, ``status``) – wie in der Pyscript-Fassung.
Der API-Schlüssel geht nur als Kopfzeile ``Authorization: Bearer …`` an Dawarich, nie in Antworten oder ins Log.
"""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    MAX_SEITEN,
    PRO_SEITE,
    UMGEBUNG_RADIUS_KM,
    ZEITLIMIT_HEALTH_S,
    ZEITLIMIT_PUNKTE_S,
    ZEITLIMIT_UMGEBUNG_S,
    ZEITLIMIT_ZEITACHSE_S,
)
from .logik import Sammler


def _sitzung(hass: HomeAssistant, zugang: dict[str, Any]) -> aiohttp.ClientSession:
    return async_get_clientsession(hass, verify_ssl=bool(zugang.get("verify", True)))


def _fehler(err: BaseException) -> str:
    if isinstance(err, (TimeoutError, asyncio.TimeoutError)):
        return "keine Antwort (Zeitüberschreitung)"
    if isinstance(err, aiohttp.ClientConnectionError):
        return "keine Verbindung"
    return type(err).__name__


async def health(hass: HomeAssistant, zugang: dict[str, Any]) -> dict[str, Any]:
    """GET /api/v1/health (ohne Anmeldung) → {ok, status, version, fehler}."""
    try:
        async with _sitzung(hass, zugang).get(
            zugang["url"] + "/api/v1/health",
            headers={"Accept": "application/json"},
            timeout=aiohttp.ClientTimeout(total=ZEITLIMIT_HEALTH_S),
        ) as antwort:
            status = antwort.status
            version = antwort.headers.get("X-Dawarich-Version")
    except Exception as err:  # noqa: BLE001 – Fehler gehören ins Ergebnis
        return {"ok": False, "status": None, "fehler": _fehler(err), "version": None}
    return {
        "ok": status == 200,
        "status": status,
        "version": version,
        "fehler": None if status == 200 else "HTTP " + str(status),
    }


async def punkte_holen(
    hass: HomeAssistant,
    zugang: dict[str, Any],
    von_iso: str,
    bis_iso: str,
    reihenfolge: str = "asc",
    pro_seite: int = PRO_SEITE,
    max_seiten: int = MAX_SEITEN,
) -> dict[str, Any]:
    """Punkte im Zeitraum seitenweise holen → {"punkte": [[lat, lon, zeitstempel, quelle_nr], …], …}.

    quelle_nr zeigt in "quellen_namen" (tracker_id: „Dawarich“ = aus HA, „google-phone-1“ = Google-Import).
    Mit pro_seite=1 und max_seiten=1 ist "gesamt" (Kopfzeile X-Total-Pages) die Anzahl im Zeitraum.
    """
    sammler = Sammler()
    kopf = {"Accept": "application/json", "Authorization": "Bearer " + str(zugang.get("key") or "")}
    gesamt = None
    seite = 1
    seiten = 1
    sitzung = _sitzung(hass, zugang)
    while seite <= min(seiten, max_seiten):
        aus = {
            "punkte": sammler.punkte,
            "quellen": sammler.quellen,
            "quellen_namen": sammler.namen,
            "roh": sammler.roh,
            "gesamt": gesamt,
        }
        try:
            async with sitzung.get(
                zugang["url"] + "/api/v1/points",
                params={
                    "start_at": von_iso,
                    "end_at": bis_iso,
                    "per_page": str(pro_seite),
                    "page": str(seite),
                    "order": reihenfolge,
                    "slim": "true",
                },
                headers=kopf,
                timeout=aiohttp.ClientTimeout(total=ZEITLIMIT_PUNKTE_S),
            ) as antwort:
                status = antwort.status
                kopf_seiten = antwort.headers.get("X-Total-Pages")
                if status != 200:
                    return dict(aus, fehler="HTTP " + str(status), status=status)
                try:
                    daten = await antwort.json(content_type=None)
                except ValueError:
                    return dict(aus, fehler="Antwort ist kein JSON", status=status)
        except Exception as err:  # noqa: BLE001
            return dict(aus, fehler=_fehler(err), status=None)
        if not isinstance(daten, list):
            return dict(aus, fehler="unerwartete Antwort", status=status, roh=str(daten)[:300])
        sammler.seite(daten)
        if seite == 1 and kopf_seiten is not None:
            try:
                gesamt = int(kopf_seiten)
            except ValueError:
                gesamt = None
        try:
            seiten = int(kopf_seiten) if kopf_seiten is not None else 1
        except ValueError:
            seiten = 1
        seite += 1
    return sammler.ergebnis(reihenfolge, gesamt)


async def _json_holen(
    hass: HomeAssistant,
    zugang: dict[str, Any],
    pfad: str,
    params: dict[str, str],
    zeitlimit: float = ZEITLIMIT_ZEITACHSE_S,
) -> dict[str, Any]:
    """GET mit API-Schlüssel → {"daten", "status", "fehler"} (Fehler stehen im Ergebnis, nie als Ausnahme)."""
    kopf = {"Accept": "application/json", "Authorization": "Bearer " + str(zugang.get("key") or "")}
    try:
        async with _sitzung(hass, zugang).get(
            zugang["url"] + pfad,
            params=params,
            headers=kopf,
            timeout=aiohttp.ClientTimeout(total=zeitlimit),
        ) as antwort:
            status = antwort.status
            if status != 200:
                return {"daten": None, "status": status, "fehler": "HTTP " + str(status)}
            try:
                daten = await antwort.json(content_type=None)
            except ValueError:
                return {"daten": None, "status": status, "fehler": "Antwort ist kein JSON"}
    except Exception as err:  # noqa: BLE001
        return {"daten": None, "status": None, "fehler": _fehler(err)}
    return {"daten": daten, "status": status, "fehler": None}


async def zeitachse_holen(hass: HomeAssistant, zugang: dict[str, Any], von_iso: str, bis_iso: str) -> dict[str, Any]:
    """GET /api/v1/timeline → {"days": [{date, summary, entries: [Besuche und Fahrten], …}]} (Entfernungen in km)."""
    return await _json_holen(
        hass, zugang, "/api/v1/timeline", {"start_at": von_iso, "end_at": bis_iso, "distance_unit": "km"}
    )


async def besuche_holen(hass: HomeAssistant, zugang: dict[str, Any], von_iso: str, bis_iso: str) -> dict[str, Any]:
    """GET /api/v1/visits → Besuche, die im Zeitraum beginnen – mit Adresse des Orts (place.address)."""
    return await _json_holen(hass, zugang, "/api/v1/visits", {"start_at": von_iso, "end_at": bis_iso})


async def umgebung_holen(hass: HomeAssistant, zugang: dict[str, Any], lat: float, lon: float) -> dict[str, Any]:
    """GET /api/v1/places/nearby → {"places": [Orte um lat/lon, nächster zuerst]} über den Geocoder von Dawarich."""
    return await _json_holen(
        hass,
        zugang,
        "/api/v1/places/nearby",
        {
            "latitude": f"{lat:.6f}",
            "longitude": f"{lon:.6f}",
            "radius": str(UMGEBUNG_RADIUS_KM),
            "limit": "5",
        },
        ZEITLIMIT_UMGEBUNG_S,
    )
