"""Problem-Sensoren je Prüfung (``binary_sensor.dawarich_problem_*``, an = Hinweis oder Fehler) – für den Verlauf
„Ausfälle“ und eigene Automationen. Attribute: stufe (ok/hinweis/fehler) und text."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import PRUEFUNGEN, REIHE, SIGNAL_AKTUALISIERT
from .kern import DawarichKern
from .sensor import alte_zustaende_entfernen, geraet


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    kern: DawarichKern = entry.runtime_data
    entitaeten = [ProblemSensor(kern, entry, k) for k in REIHE]
    alte_zustaende_entfernen(hass, entitaeten)
    async_add_entities(entitaeten)


class ProblemSensor(BinarySensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, kern: DawarichKern, entry: ConfigEntry, schluessel: str) -> None:
        eid, name, icon = PRUEFUNGEN[schluessel]
        self._kern = kern
        self._schluessel = schluessel
        self.entity_id = eid
        self._attr_unique_id = f"{entry.entry_id}_problem_{schluessel}"
        self._attr_name = "Prüfung: " + name  # → „Dawarich Prüfung: GPS“ …
        self._attr_icon = icon
        self._attr_device_info = geraet(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_AKTUALISIERT, self._aktualisiert))

    @callback
    def _aktualisiert(self) -> None:
        self.async_write_ha_state()

    def _p(self) -> dict[str, Any]:
        return (self._kern.ergebnis.get("pruefungen") or {}).get(self._schluessel) or {}

    @property
    def is_on(self) -> bool | None:
        p = self._p()
        return p.get("an") if p else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        p = self._p()
        return {"stufe": p.get("stufe"), "text": p.get("text")} if p else {}
