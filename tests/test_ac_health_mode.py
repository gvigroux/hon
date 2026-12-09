"""AC Health Mode: enum string coercion, settings_command sync, and fixed->enum promotion (#214, #241, #333, #398)."""
import copy
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.hon.base import HonBaseBinarySensorEntity
from custom_components.hon.device import HonDevice
from custom_components.hon.parameter import HonParameterEnum, HonParameterFixed
from custom_components.hon.switch import HonSwitchEntity, HonSwitchEntityDescription


def _range(lo, hi, step, default):
    return {
        "typology": "range",
        "minimumValue": str(lo),
        "maximumValue": str(hi),
        "incrementValue": str(step),
        "defaultValue": str(default),
    }


def _fixed(val):
    return {"typology": "fixed", "mandatory": 1, "fixedValue": str(val)}


def _enum(values, default):
    return {"typology": "enum", "mandatory": 1, "enumValues": values, "defaultValue": str(default)}


def _ac_commands(health_schema):
    base_params = {
        "onOffStatus": _fixed("1"),
        "machMode": _enum([0, 1, 2, 4, 6], "0"),
        "tempSel": _range(16, 30, 1, 22),
        "windSpeed": _enum([1, 2, 3, 5], "5"),
        "muteStatus": _range(0, 1, 1, 0),
        "echoStatus": _range(0, 1, 1, 0),
        "healthMode": health_schema,
    }
    return {
        "applianceModel": {},
        "options": {},
        "dictionaryId": "x",
        "settings": {"setParameters": {"parameters": copy.deepcopy(base_params)}},
        "startProgram": {
            "PROGRAMS.AC.IOT_HEAT": {"parameters": copy.deepcopy(base_params)},
        },
        "stopProgram": {
            "parameters": {
                **copy.deepcopy(base_params),
                "onOffStatus": _fixed("0"),
            }
        },
    }


APPLIANCE_AC = {
    "brand": "haier",
    "applianceTypeName": "AC",
    "applianceTypeId": 11,
    "macAddress": "08-b6-1f-1f-d6-a8",
    "modelName": "AS35TAEHRA-THC",
    "applianceModelId": "551",
    "serialNumber": "S",
    "fwVersion": "5.15.0",
    "nickName": "Living Room",
}


async def _make_device(commands, appliance=None, shadow_params=None):
    hon = MagicMock()
    hon.load_commands = AsyncMock(return_value=copy.deepcopy(commands))
    hon.send_command = AsyncMock(return_value=True)
    dev = HonDevice(hon, MagicMock(), appliance or APPLIANCE_AC)
    await dev.load_commands()
    dev._attributes = {
        "parameters": {
            "onOffStatus": "1",
            "machMode": "4",
            "tempSel": "24.00",
            "windSpeed": "5",
            "muteStatus": "0",
            "echoStatus": "0",
            "healthMode": "0",
            **(shadow_params or {}),
        }
    }
    return dev, hon


def _make_switch(dev, key, name="Health Mode", invert=False):
    coordinator = MagicMock()
    coordinator.device = dev
    coordinator.async_set = AsyncMock(return_value=True)
    coordinator.async_set_updated_data = MagicMock()
    desc = HonSwitchEntityDescription(key=key, name=name)
    ent = HonSwitchEntity(MagicMock(), coordinator, MagicMock(), dev.appliance, desc, invert=invert)
    ent.async_write_ha_state = MagicMock()
    return ent


def test_enum_parameter_accepts_int_and_str():
    param = HonParameterEnum("healthMode", _enum([0, 1], "0"))
    param.value = 1
    assert param.value == "1"
    param.value = "0"
    assert param.value == "0"
    with pytest.raises(ValueError):
        param.value = 2


@pytest.mark.asyncio
async def test_health_mode_enum_switch_sends_live_state_and_string_value():
    """Models exposing healthMode as enum ([0, 1]) must not raise ValueError (#214, #398)."""
    dev, hon = await _make_device(_ac_commands(_enum([0, 1], "0")))
    sw = _make_switch(dev, "healthMode")
    assert sw.is_on is False

    await sw.async_turn_on()
    hon.send_command.assert_awaited_once()
    _, cmd_name, params, _ = hon.send_command.await_args.args
    assert cmd_name == "settings"
    assert params["healthMode"] == "1"
    # Live shadow state (Heat at 24C) must be preserved, not overwritten with schema defaults.
    assert params["machMode"] == "4"
    assert params["tempSel"] == 24
    assert sw.is_on is True

    await sw.async_turn_off()
    _, _, params_off, _ = hon.send_command.await_args.args
    assert params_off["healthMode"] == "0"
    assert params_off["machMode"] == "4"
    assert sw.is_on is False


@pytest.mark.asyncio
async def test_fixed_health_mode_promoted_on_ac_settings_and_start_program_only():
    """Haier ACs with fixedValue='0' healthMode (e.g. AS25/35TAEHRA-THC) can toggle and preserve it."""
    dev, hon = await _make_device(_ac_commands(_fixed("0")))

    assert isinstance(dev.commands["settings"].parameters["healthMode"], HonParameterEnum)
    assert isinstance(dev.commands["startProgram"].parameters["healthMode"], HonParameterEnum)
    # stopProgram keeps healthMode fixed at '0' so stopping the AC turns Health Mode off.
    assert isinstance(dev.commands["stopProgram"].parameters["healthMode"], HonParameterFixed)
    assert dev.commands["stopProgram"].parameters["healthMode"].value == "0"

    sw = _make_switch(dev, "healthMode")
    await sw.async_turn_on()
    _, cmd_name, params, _ = hon.send_command.await_args.args
    assert cmd_name == "settings"
    assert params["healthMode"] == "1"
    assert sw.is_on is True

    # Subsequent temperature change via settings_command must keep healthMode='1'.
    await dev.settings_command({"tempSel": 23}).send()
    _, _, params2, _ = hon.send_command.await_args.args
    assert params2["tempSel"] == 23
    assert params2["healthMode"] == "1"


@pytest.mark.asyncio
async def test_fixed_health_mode_not_promoted_on_non_ac():
    non_ac = {**APPLIANCE_AC, "applianceTypeName": "WM", "applianceTypeId": 1}
    dev, _ = await _make_device(_ac_commands(_fixed("0")), appliance=non_ac)
    assert isinstance(dev.commands["settings"].parameters["healthMode"], HonParameterFixed)


@pytest.mark.asyncio
async def test_range_switch_and_binary_sensor_handle_typed_cached_values():
    """settings_command() writes typed int values back into parameters; is_on must stay accurate."""
    dev, _ = await _make_device(_ac_commands(_enum([0, 1], "0")))
    mute_sw = _make_switch(dev, "muteStatus", name="Silent Mode")
    coordinator = MagicMock()
    coordinator.device = dev
    mute_bs = HonBaseBinarySensorEntity(coordinator, APPLIANCE_AC, "muteStatus", "Mute")

    await mute_sw.async_turn_on()
    assert mute_sw.is_on is True
    mute_bs.coordinator_update()
    assert mute_bs.is_on is True

    # Trigger another settings_command() so attributes["parameters"]["muteStatus"] holds int 1.
    dev.settings_command({"tempSel": 25})
    assert mute_sw.is_on is True
    mute_bs.coordinator_update()
    assert mute_bs.is_on is True
