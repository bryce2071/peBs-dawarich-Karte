"""Einrichtung, Optionen und Texte."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import ha_attrappe
from conftest import AKKU, SENDER, TRACKER
import yaml

from custom_components.dawarich_karte import const
from custom_components.dawarich_karte.config_flow import DawarichKarteConfigFlow, DawarichKarteOptionsFlow

ORDNER = Path(__file__).resolve().parents[1] / "custom_components" / "dawarich_karte"
DE = json.loads((ORDNER / "translations" / "de.json").read_text(encoding="utf-8"))
EN = json.loads((ORDNER / "translations" / "en.json").read_text(encoding="utf-8"))
DIENSTE = yaml.safe_load((ORDNER / "services.yaml").read_text(encoding="utf-8"))
MANIFEST = json.loads((ORDNER / "manifest.json").read_text(encoding="utf-8"))


def felder(form: dict[str, Any]) -> dict[str, Any]:
    return {str(k): k for k in form["data_schema"].schema}


async def test_einrichtung_mit_vorschlaegen(hass: ha_attrappe.FakeHass) -> None:
    flow = DawarichKarteConfigFlow()
    flow.hass = hass
    form = await flow.async_step_user()
    f = felder(form)
    assert set(f) == {"tracker", "akku", "sender"}  # nur ein Dawarich-Eintrag: keine Auswahl
    assert f["tracker"].description == {"suggested_value": TRACKER}
    assert f["akku"].description == {"suggested_value": AKKU}
    assert f["sender"].description == {"suggested_value": SENDER}
    fertig = await flow.async_step_user({"tracker": TRACKER, "sender": SENDER})
    assert fertig["type"] == "create_entry"
    assert fertig["options"] == {"tracker": TRACKER, "akku": "", "sender": SENDER, "dawarich_eintrag": ""}


async def test_ohne_dawarich_und_mit_pyscript(hass: ha_attrappe.FakeHass) -> None:
    flow = DawarichKarteConfigFlow()
    flow.hass = hass
    hass.services.vorhanden.add(("pyscript", "dawarich_punkte"))
    assert (await flow.async_step_user({"tracker": TRACKER}))["errors"] == {"base": "pyscript_aktiv"}
    hass.config_entries.liste.clear()
    assert (await flow.async_step_user())["errors"] == {"base": "keine_dawarich"}


async def test_mehrere_dawarich_eintraege_und_optionen(hass: ha_attrappe.FakeHass) -> None:
    hass.config_entries.liste.append(SimpleNamespace(domain="dawarich", entry_id="dw2", title="Zweiter", data={}))
    flow = DawarichKarteOptionsFlow()
    flow.hass = hass
    flow.config_entry = ha_attrappe.ConfigEntry(hass, {"tracker": "device_tracker.anderes", "sender": SENDER})
    form = await flow.async_step_init()
    f = felder(form)
    assert "dawarich_eintrag" in f and f["tracker"].description == {"suggested_value": "device_tracker.anderes"}
    fertig = await flow.async_step_init({"tracker": TRACKER, "sender": SENDER, "dawarich_eintrag": "dw2"})
    assert fertig["data"]["dawarich_eintrag"] == "dw2"


def schluessel(baum: Any, pfad: str = "") -> set[str]:
    if not isinstance(baum, dict):
        return {pfad}
    aus: set[str] = set()
    for k, v in baum.items():
        aus |= schluessel(v, f"{pfad}/{k}")
    return aus


def test_texte_vollstaendig(tmp_path: Path) -> None:
    assert schluessel(DE) == schluessel(EN)
    assert set(DIENSTE) == set(const.DIENSTE)
    for sprache in (DE, EN):
        for name, eintrag in DIENSTE.items():
            felder_yaml = set((eintrag or {}).get("fields", {}))
            text = sprache["services"][name]
            assert text["name"] and text["description"] and set(text.get("fields", {})) == felder_yaml
        assert {"keine_dawarich", "pyscript_aktiv"} <= set(sprache["config"]["error"])
        assert {"tracker", "akku", "sender", "dawarich_eintrag"} == set(sprache["config"]["step"]["user"]["data"])
        assert sprache["options"]["step"]["init"]["data"] == sprache["config"]["step"]["user"]["data"]
    hass = ha_attrappe.FakeHass(str(tmp_path))
    flow = DawarichKarteConfigFlow()
    flow.hass = hass
    assert asyncio.run(flow.async_step_user())["errors"] == {"base": "keine_dawarich"}


def test_versionen_gleich() -> None:
    karte = (ORDNER / "frontend" / const.KARTE_DATEI).read_text(encoding="utf-8")
    assert MANIFEST["version"] == const.VERSION
    assert f'const DAWARICH_KARTE_VERSION = "{const.VERSION}";' in karte
    assert MANIFEST["domain"] == const.DOMAIN and MANIFEST["single_config_entry"] is True
