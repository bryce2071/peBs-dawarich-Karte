"""Sensoren der Dawarich-Prüfung (gleiche Entitäts-IDs wie die frühere Pyscript-Fassung und das YAML-Paket).

- ``sensor.dawarich_pruefung``: OK / Hinweis / Fehler, Attribute stufe, meldung, pruefungen, geprueft, punkte_heute,
  ha_positionen_heute, quellen_heute, letzter_punkt, letzte_position_ha, dawarich_version, dawarich_url
- ``sensor.dawarich_punkte_heute``: Punkte mit Zeitstempel heute in Dawarich
- ``sensor.dawarich_letzter_punkt``: Zeitpunkt des neuesten Punkts in Dawarich
- ``sensor.dawarich_ha_positionen_heute``: Positionen, die HA heute an Dawarich weitergegeben hat (jede Änderung des
  Trackers mit Koordinaten), Attribute tag und ungenau (> 100 m); beginnt um Mitternacht bei 0, übersteht Neustarts
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import RestoreSensor, SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.util import dt as dt_util

from .const import DOMAIN, GERAET, HA_ZAEHLER, LETZTER_PUNKT, NAME, PUNKTE_HEUTE, SIGNAL_AKTUALISIERT, STATUS, VERSION
from .kern import DawarichKern

UNGENAU_M = 100


def geraet(entry: ConfigEntry) -> DeviceInfo:
    """Ein Gerät „Dawarich“ für alle Entitäten. Home Assistant setzt den Gerätenamen vor die Entitätsnamen, daher heißen
    die Entitäten nur „Prüfung“, „Punkte heute“ … und erscheinen als „Dawarich Prüfung“, „Dawarich Punkte heute“ …"""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=GERAET,
        manufacturer=NAME,
        model="Karte und Selbstprüfung Handy → HA → Dawarich",
        entry_type=DeviceEntryType.SERVICE,
        sw_version=VERSION,
    )


def alte_zustaende_entfernen(hass: HomeAssistant, entitaeten: list[Any]) -> None:
    """Die Zustände der früheren Pyscript-Fassung haben keinen Registry-Eintrag. Ohne Aufräumen bekämen die neuen
    Entitäten sonst andere IDs (…_2)."""
    registry = er.async_get(hass)
    for e in entitaeten:
        if e.entity_id and registry.async_get(e.entity_id) is None and hass.states.get(e.entity_id) is not None:
            hass.states.async_remove(e.entity_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    kern: DawarichKern = entry.runtime_data
    entitaeten: list[SensorEntity] = [
        StatusSensor(kern, entry),
        PunkteHeuteSensor(kern, entry),
        LetzterPunktSensor(kern, entry),
        HaPositionenSensor(kern, entry),
    ]
    alte_zustaende_entfernen(hass, entitaeten)
    async_add_entities(entitaeten)


class _Basis(SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, kern: DawarichKern, entry: ConfigEntry, schluessel: str, entity_id: str, name: str) -> None:
        self._kern = kern
        self.entity_id = entity_id
        self._attr_unique_id = f"{entry.entry_id}_{schluessel}"
        self._attr_name = name
        self._attr_device_info = geraet(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_AKTUALISIERT, self._aktualisiert))

    @callback
    def _aktualisiert(self) -> None:
        self.async_write_ha_state()


class StatusSensor(_Basis):
    """Gesamtergebnis der Prüfung."""

    _unrecorded_attributes = frozenset({"pruefungen", "quellen_heute", "geprueft", "dawarich_url"})

    def __init__(self, kern: DawarichKern, entry: ConfigEntry) -> None:
        super().__init__(kern, entry, "pruefung", STATUS, "Prüfung")

    @property
    def native_value(self) -> str | None:
        return (self._kern.ergebnis.get("status") or {}).get("wert")

    @property
    def icon(self) -> str:
        return (self._kern.ergebnis.get("status") or {}).get("icon") or "mdi:map-marker-question-outline"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return dict((self._kern.ergebnis.get("status") or {}).get("attribute") or {})


class PunkteHeuteSensor(_Basis):
    _attr_icon = "mdi:map-marker-multiple-outline"
    _attr_native_unit_of_measurement = "Punkte"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, kern: DawarichKern, entry: ConfigEntry) -> None:
        super().__init__(kern, entry, "punkte_heute", PUNKTE_HEUTE, "Punkte heute")

    @property
    def native_value(self) -> int | None:
        return self._kern.ergebnis.get("punkte_heute")


class LetzterPunktSensor(_Basis):
    _attr_icon = "mdi:map-marker-check-outline"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, kern: DawarichKern, entry: ConfigEntry) -> None:
        super().__init__(kern, entry, "letzter_punkt", LETZTER_PUNKT, "letzter Punkt")

    @property
    def native_value(self) -> datetime | None:
        return self._kern.ergebnis.get("letzter_punkt")


class HaPositionenSensor(RestoreSensor):
    """Zählt die Positionen, die HA heute an Dawarich weitergibt (jede Änderung des Trackers mit Koordinaten –
    auch reine Attributänderungen, also neue Koordinaten in derselben Zone)."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_icon = "mdi:cellphone-marker"
    _attr_native_unit_of_measurement = "Positionen"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, kern: DawarichKern, entry: ConfigEntry) -> None:
        self._kern = kern
        self.entity_id = HA_ZAEHLER
        self._attr_unique_id = f"{entry.entry_id}_ha_positionen"
        self._attr_name = "HA-Positionen heute"
        self._attr_device_info = geraet(entry)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        heute = str(dt_util.now().date())
        z = {"tag": heute, "anzahl": 0, "ungenau": 0}
        alt = await self.async_get_last_state()
        if alt is not None and alt.attributes.get("tag") == heute:
            try:
                z["anzahl"] = int(float(alt.state))
            except (TypeError, ValueError):
                z["anzahl"] = 0
            try:
                z["ungenau"] = int(alt.attributes.get("ungenau") or 0)
            except (TypeError, ValueError):
                z["ungenau"] = 0
        self._kern.zaehler = z
        if self._kern.tracker:
            self.async_on_remove(async_track_state_change_event(self.hass, [self._kern.tracker], self._position))
        self.async_on_remove(async_track_time_change(self.hass, self._mitternacht, hour=0, minute=0, second=0))

    def _neuer_tag(self) -> bool:
        heute = str(dt_util.now().date())
        if self._kern.zaehler.get("tag") == heute:
            return False
        self._kern.zaehler = {"tag": heute, "anzahl": 0, "ungenau": 0}
        return True

    @callback
    def _position(self, event: Event) -> None:
        geaendert = self._neuer_tag()
        neu = event.data.get("new_state")
        if neu is not None:
            a = neu.attributes
            lat, lon = a.get("latitude"), a.get("longitude")
            if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
                self._kern.zaehler["anzahl"] += 1
                try:
                    if float(a.get("gps_accuracy") or 0) > UNGENAU_M:
                        self._kern.zaehler["ungenau"] += 1
                except (TypeError, ValueError):
                    pass
                geaendert = True
        if geaendert:
            self.async_write_ha_state()

    @callback
    def _mitternacht(self, _jetzt: datetime | None = None) -> None:
        if self._neuer_tag():
            self.async_write_ha_state()

    @property
    def native_value(self) -> int:
        return int(self._kern.zaehler.get("anzahl") or 0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"tag": self._kern.zaehler.get("tag"), "ungenau": int(self._kern.zaehler.get("ungenau") or 0)}
