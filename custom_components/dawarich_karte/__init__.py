"""Dawarich-Karte und Prüfung – der Weg eines Tages aus Dawarich auf der Karte von Home Assistant und eine
Selbstprüfung, ob die Positionen vom Handy über Home Assistant in Dawarich ankommen.

Aufbau
- Voraussetzung: die Dawarich-Integration (dawarich-home-assistant). Sie schickt jede Position des Handys an Dawarich;
  Adresse und API-Schlüssel liest diese Integration zur Laufzeit aus deren Eintrag.
- Karte ``custom:dawarich-karte`` (wird automatisch geladen): Weg je Tag oder 24 Stunden, Säulen je Stunde
  HA ↔ Dawarich und die Stationen des Tages (Orte und Fahrten wie in der Google-Zeitachse).
- Dienste ``dawarich_karte.punkte`` und ``dawarich_karte.zeitachse`` (für die Karte) und ``dawarich_karte.pruefen``.
- Sensoren ``sensor.dawarich_pruefung``, ``binary_sensor.dawarich_problem_*``, ``sensor.dawarich_punkte_heute``,
  ``sensor.dawarich_letzter_punkt``, ``sensor.dawarich_ha_positionen_heute``.
"""

from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DIENSTE, DOMAIN, KARTE_URL, NUR_ANTWORT, PYSCRIPT_DIENST, STATIC_URL
from .kern import DawarichKern

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_DIENST_SCHEMA = vol.Schema({}, extra=vol.ALLOW_EXTRA)

type DawarichConfigEntry = ConfigEntry[DawarichKern]


def pyscript_fassung_aktiv(hass: HomeAssistant) -> bool:
    """True, solange die frühere Pyscript-Fassung (pyscript/dawarich.py) läuft."""
    return hass.services.has_service(*PYSCRIPT_DIENST)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Dienste einmalig anmelden (sie greifen auf den geladenen Eintrag zu)."""

    async def _ausfuehren(call: ServiceCall) -> ServiceResponse:
        kern: DawarichKern | None = None
        for eintrag in hass.config_entries.async_entries(DOMAIN):
            if eintrag.state is ConfigEntryState.LOADED:
                kern = eintrag.runtime_data
        if kern is None:
            raise ServiceValidationError("Dawarich-Karte und Prüfung ist nicht eingerichtet oder noch nicht geladen.")
        return await kern.async_dienst(call.service, dict(call.data))

    for name in DIENSTE:
        hass.services.async_register(
            DOMAIN,
            name,
            _ausfuehren,
            schema=_DIENST_SCHEMA,
            supports_response=SupportsResponse.ONLY if name in NUR_ANTWORT else SupportsResponse.OPTIONAL,
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: DawarichConfigEntry) -> bool:
    if pyscript_fassung_aktiv(hass):
        raise ConfigEntryNotReady("Die Pyscript-Fassung (pyscript/dawarich.py) läuft noch – bitte zuerst entfernen.")
    kern = DawarichKern(hass, entry)
    entry.async_on_unload(kern.async_stop)
    await kern.async_start()
    entry.runtime_data = kern
    entry.async_on_unload(lambda: _frontend_abmelden(hass))
    await _frontend_anmelden(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_optionen_geaendert))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DawarichConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _optionen_geaendert(hass: HomeAssistant, entry: DawarichConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def _frontend_anmelden(hass: HomeAssistant) -> None:
    """Karte ausliefern und auf allen Dashboards laden (keine Dashboard-Ressource nötig)."""
    merker = hass.data.setdefault(DOMAIN, {})
    if not merker.get("statisch"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), True)]
        )
        merker["statisch"] = True
    frontend.add_extra_js_url(hass, KARTE_URL)
    merker["karte"] = True


def _frontend_abmelden(hass: HomeAssistant) -> None:
    merker = hass.data.setdefault(DOMAIN, {})
    if merker.pop("karte", False):
        frontend.remove_extra_js_url(hass, KARTE_URL)
