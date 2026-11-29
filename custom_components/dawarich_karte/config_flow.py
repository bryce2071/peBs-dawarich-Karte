"""Einrichtung und Optionen: Handy (Tracker, Akku), Sender-Sensor und Eintrag der Dawarich-Integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    DAWARICH_DOMAIN,
    DOMAIN,
    NAME,
    OPT_AKKU,
    OPT_EINTRAG,
    OPT_SENDER,
    OPT_TRACKER,
    PYSCRIPT_DIENST,
    SENDER_STANDARD,
)


def _dawarich_eintraege(hass: HomeAssistant) -> list[Any]:
    return list(hass.config_entries.async_entries(DAWARICH_DOMAIN))


def _vorschlaege(hass: HomeAssistant) -> dict[str, str]:
    """Sinnvolle Vorgaben: Tracker aus der Dawarich-Integration, Akku-Sensor dazu, Sender-Sensor."""
    eintraege = _dawarich_eintraege(hass)
    tracker = str(eintraege[0].data.get("device") or "") if eintraege else ""
    if not tracker.startswith("device_tracker."):
        tracker = ""
    akku = ""
    if tracker:
        kandidat = "sensor." + tracker.split(".", 1)[1] + "_battery_level"
        if hass.states.get(kandidat) is not None:
            akku = kandidat
    sender = SENDER_STANDARD if hass.states.get(SENDER_STANDARD) is not None else ""
    return {OPT_TRACKER: tracker, OPT_AKKU: akku, OPT_SENDER: sender}


def _schema(hass: HomeAssistant, werte: dict[str, Any]) -> vol.Schema:
    def vorschlag(k: str) -> dict[str, Any]:
        return {"suggested_value": werte[k]} if werte.get(k) else {}

    felder: dict[Any, Any] = {
        vol.Required(OPT_TRACKER, description=vorschlag(OPT_TRACKER)): EntitySelector(
            EntitySelectorConfig(domain="device_tracker")
        ),
        vol.Optional(OPT_AKKU, description=vorschlag(OPT_AKKU)): EntitySelector(EntitySelectorConfig(domain="sensor")),
        vol.Required(OPT_SENDER, description=vorschlag(OPT_SENDER)): EntitySelector(
            EntitySelectorConfig(domain="sensor")
        ),
    }
    eintraege = _dawarich_eintraege(hass)
    if len(eintraege) > 1:
        felder[vol.Optional(OPT_EINTRAG, description=vorschlag(OPT_EINTRAG))] = SelectSelector(
            SelectSelectorConfig(
                options=[SelectOptionDict(value=e.entry_id, label=str(e.title or e.entry_id)) for e in eintraege],
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    return vol.Schema(felder)


def _uebernehmen(eingabe: dict[str, Any]) -> dict[str, str]:
    return {k: str(eingabe.get(k) or "").strip() for k in (OPT_TRACKER, OPT_AKKU, OPT_SENDER, OPT_EINTRAG)}


class DawarichKarteConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ein Schritt; setzt die Dawarich-Integration voraus."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if not _dawarich_eintraege(self.hass):
            errors["base"] = "keine_dawarich"
        elif self.hass.services.has_service(*PYSCRIPT_DIENST):
            errors["base"] = "pyscript_aktiv"
        elif user_input is not None:
            return self.async_create_entry(title=NAME, data={}, options=_uebernehmen(user_input))
        werte = {**_vorschlaege(self.hass), **(user_input or {})}
        return self.async_show_form(step_id="user", data_schema=_schema(self.hass, werte), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DawarichKarteOptionsFlow()


class DawarichKarteOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_uebernehmen(user_input))
        werte = {**_vorschlaege(self.hass), **dict(self.config_entry.options)}
        return self.async_show_form(step_id="init", data_schema=_schema(self.hass, werte))
