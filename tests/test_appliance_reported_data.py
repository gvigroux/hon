"""Data reported by Candy DW CF 3C7F0X, Candy WM RP 696BWMRR/1-S and Haier AC AS35TAEHRA-THC."""
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.hon import binary_sensor, sensor
from custom_components.hon.const import DOMAIN
from custom_components.hon.device import HonDevice


def _appliance(type_id, type_name, **extra):
    return {
        "brand": "candy", "applianceTypeName": type_name, "applianceTypeId": type_id,
        "macAddress": "00-00-00-00-00-01", "modelName": "M", "applianceModelId": "1",
        "serialNumber": "S", "fwVersion": "1.0.0", "nickName": "Device", **extra,
    }


def _program(position):
    return {"parameters": {"prPosition": {"typology": "fixed", "fixedValue": position}}}


DW = _appliance(9, "DW")
WM = _appliance(1, "WM")
AC = _appliance(11, "AC", lastSelfClean="2025-12-01T21:06:35.327Z", lastCheckUp="2025-09-25T22:07:39.934Z")

DW_PARAMETERS = {
    "temp45to55": "212", "temp60to65": "206", "temp70to75": "82", "program3": "211", "program15": "0",
    "hygiene": "1", "intensive": "0", "detectedLoadLevel": "0", "currentCycleTime": "0",
}
DW_PROGRAMS = {"PROGRAMS.DW.ECO": _program("3"), "PROGRAMS.DW.IOT_PARTY": _program("3")}
WM_PARAMETERS = {"temp0to30": "62", "temp40": "605", "temp60to90": "11", "program7": "14", "prewash": "0", "goodNight": "1"}
WM_PROGRAMS = {"PROGRAMS.WM_WD.RAPID_44_MIN": _program("7"), "PROGRAMS.WM_WD.RAPID_14_MIN": _program("7")}
WM_STATISTICS = {"programsCounter": 677, "mostUsedPrograms": [
    {"count": 490, "programName": "PROGRAMS.WM_WD.MIX_AND_COLOUR_59"},
    {"count": 108, "programName": "PROGRAMS.WM_WD.SPECIAL_39_FULL_LOAD"},
]}


async def _entities(platform, appliance, parameters, programs=None, statistics=None, attributes=None):
    commands = {"applianceModel": {}, "options": {}, "dictionaryId": "x"}
    if programs:
        commands["startProgram"] = programs
    hon = MagicMock()
    hon.load_commands = AsyncMock(return_value=commands)
    device = HonDevice(hon, MagicMock(), appliance)
    await device.load_commands()
    device._attributes = {"parameters": dict(parameters), **(attributes or {})}
    device._statistics = statistics or {}
    coordinator = MagicMock(device=device, async_request_refresh=AsyncMock())
    hon.appliances = [appliance]
    hon.async_get_coordinator = AsyncMock(return_value=coordinator)
    hass = MagicMock(data={DOMAIN: {"u": hon}})
    added = []
    await platform.async_setup_entry(hass, MagicMock(unique_id="u"), added.extend)
    return {entity._attr_name.removeprefix("Device "): entity for entity in added}


@pytest.mark.asyncio
async def test_dishwasher_counters_and_levels():
    found = await _entities(sensor, DW, DW_PARAMETERS, DW_PROGRAMS)
    assert found["Total cycles"]._attr_native_value == 500
    assert found["Washes at 45-55°C"]._attr_native_value == 212
    assert found["Detected load level"]._attr_native_value == "0"
    assert found["Current cycle time"]._attr_entity_registry_enabled_default is False


@pytest.mark.asyncio
async def test_program_counter_uses_the_standard_program_name():
    found = await _entities(sensor, DW, DW_PARAMETERS, DW_PROGRAMS)
    eco = found["Eco cycles"]
    assert eco._attr_native_value == 211
    assert eco._attr_unique_id == "00-00-00-00-00-01_program3"
    assert eco._attr_entity_registry_enabled_default is False
    assert eco._attr_extra_state_attributes == {"position": "3", "programs": ["eco"]}
    assert len([e for e in found.values() if isinstance(e, sensor.HonBaseProgramCycles)]) == 1


@pytest.mark.asyncio
async def test_position_shared_by_several_programs():
    found = await _entities(sensor, WM, WM_PARAMETERS, WM_PROGRAMS)
    assert found["Rapid 44 min / Rapid 14 min cycles"]._attr_native_value == 14


@pytest.mark.asyncio
async def test_washer_total_and_most_used_program():
    found = await _entities(sensor, WM, WM_PARAMETERS, WM_PROGRAMS, WM_STATISTICS)
    assert found["Total cycles"]._attr_native_value == 678
    most_used = found["Most used program"]
    assert most_used._attr_native_value == "mix_and_colour_59"
    assert most_used._attr_extra_state_attributes["programs"]["special_39_full_load"] == 108
    assert most_used.translation_key == "programs_wm"


@pytest.mark.asyncio
async def test_most_used_program_is_unknown_without_data():
    found = await _entities(sensor, DW, {}, None, {"programsCounter": 0, "mostUsedPrograms": []})
    assert found["Most used program"]._attr_native_value is None


@pytest.mark.asyncio
async def test_unparsable_counter_makes_the_total_unknown():
    found = await _entities(sensor, WM, dict(WM_PARAMETERS, temp40="abc"))
    assert found["Total cycles"]._attr_native_value is None


@pytest.mark.asyncio
async def test_cloud_dates():
    event = {"lastConnEvent": {"category": "CONNECTED", "instantTime": "2026-12-11T08:58:16Z"}}
    found = await _entities(sensor, AC, {}, attributes=event)
    assert found["Last self clean"]._attr_native_value == datetime(2025, 12, 1, 21, 6, 35, 327000, tzinfo=timezone.utc)
    assert found["Last check-up"]._attr_native_value.year == 2025
    assert found["Last connection change"]._attr_native_value == datetime(2026, 12, 11, 8, 58, 16, tzinfo=timezone.utc)
    assert found["Last connection change"]._attr_entity_registry_enabled_default is False


@pytest.mark.asyncio
async def test_nothing_new_without_the_keys():
    found = await _entities(sensor, AC | {"lastSelfClean": None, "lastCheckUp": None}, {"onOffStatus": "1"})
    assert list(found) == ["Program name"]


@pytest.mark.asyncio
async def test_program_options():
    dishwasher = await _entities(binary_sensor, DW, DW_PARAMETERS)
    washer = await _entities(binary_sensor, WM, WM_PARAMETERS)
    assert dishwasher["Hygiene"]._attr_is_on is True
    assert dishwasher["Intensive"]._attr_is_on is False
    assert washer["Good night"]._attr_is_on is True
    assert washer["Prewash"]._attr_is_on is False
    assert "Intensive" not in washer


@pytest.mark.asyncio
@pytest.mark.parametrize("category, expected", [("CONNECTED", True), ("DISCONNECTED", False)])
async def test_connection_and_self_clean(category, expected):
    found = await _entities(binary_sensor, AC, {"selfCleaningStatus": "1"}, attributes={"lastConnEvent": {"category": category}})
    assert found["Connected"]._attr_is_on is expected
    assert found["Self clean"]._attr_is_on is True
    assert "Steri clean 56°C" not in found
