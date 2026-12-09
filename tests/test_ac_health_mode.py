"""AC Health Mode & dynamic swing modes (#214, #241, #333, #398)."""
import copy
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from homeassistant.components.climate.const import (
    ClimateEntityFeature,
    SWING_BOTH,
    SWING_HORIZONTAL,
    SWING_OFF,
    SWING_VERTICAL,
)
from custom_components.hon.base import HonBaseBinarySensorEntity
from custom_components.hon.climate import HonClimateEntity
from custom_components.hon.const import DOMAIN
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


def _ac_commands(health_schema, horiz_schema=None, vert_schema=None):
    base_params = {
        "onOffStatus": _fixed("1"),
        "machMode": _enum([0, 1, 2, 4, 6], "0"),
        "tempSel": _range(16, 30, 1, 22),
        "windSpeed": _enum([1, 2, 3, 5], "5"),
        "windDirectionHorizontal": horiz_schema or _fixed("0"),
        "windDirectionVertical": vert_schema or _enum([2, 4, 5, 6, 7, 8], "5"),
        "muteStatus": _range(0, 1, 1, 0),
        "echoStatus": _range(0, 1, 1, 0),
        "healthMode": health_schema,
        "ch2oCleaningStatus": _fixed("0"),
        "pm2p5CleaningStatus": _fixed("0"),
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
    "connectivity": "wifi",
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
            "tempIndoor": "20.50",
            "windSpeed": "5",
            "windDirectionHorizontal": "0",
            "windDirectionVertical": "5",
            "muteStatus": "0",
            "echoStatus": "0",
            "healthMode": "0",
            "ch2oCleaningStatus": "0",
            "pm2p5CleaningStatus": "0",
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


def _make_climate(dev):
    coordinator = MagicMock()
    coordinator.device = dev
    hass = MagicMock()
    hass.data = {DOMAIN: {"u": MagicMock()}}
    entry = MagicMock()
    entry.unique_id = "u"
    ent = HonClimateEntity(hass, coordinator, entry, dev.appliance)
    ent.async_write_ha_state = MagicMock()
    ent.start_watcher = MagicMock()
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
    assert params["ch2oCleaningStatus"] == "1"
    assert params["pm2p5CleaningStatus"] == "1"
    # Live shadow state (Heat at 24C) must be preserved, not overwritten with schema defaults.
    assert params["machMode"] == "4"
    assert params["tempSel"] == 24
    assert sw.is_on is True

    await sw.async_turn_off()
    _, _, params_off, _ = hon.send_command.await_args.args
    assert params_off["healthMode"] == "0"
    assert params_off["ch2oCleaningStatus"] == "0"
    assert params_off["pm2p5CleaningStatus"] == "0"
    assert params_off["machMode"] == "4"
    assert sw.is_on is False


@pytest.mark.asyncio
async def test_fixed_health_mode_promoted_and_survives_other_settings():
    """Haier ACs with fixedValue='0' healthMode must also keep ch2o/pm2p5 synced across temp/silent changes."""
    dev, hon = await _make_device(_ac_commands(_fixed("0")))

    for key in ("healthMode", "ch2oCleaningStatus", "pm2p5CleaningStatus"):
        assert isinstance(dev.commands["settings"].parameters[key], HonParameterEnum)
        assert isinstance(dev.commands["startProgram"].parameters[key], HonParameterEnum)
        assert isinstance(dev.commands["stopProgram"].parameters[key], HonParameterFixed)
        assert dev.commands["stopProgram"].parameters[key].value == "0"

    health_sw = _make_switch(dev, "healthMode")
    silent_sw = _make_switch(dev, "muteStatus", name="Silent Mode")

    await health_sw.async_turn_on()
    _, _, p1, _ = hon.send_command.await_args.args
    assert (p1["healthMode"], p1["ch2oCleaningStatus"], p1["pm2p5CleaningStatus"]) == ("1", "1", "1")
    assert health_sw.is_on is True

    # Turning Silent Mode ON immediately (before next cloud poll) must keep all 3 health flags at '1'.
    await silent_sw.async_turn_on()
    _, _, p2, _ = hon.send_command.await_args.args
    assert p2["muteStatus"] == 1
    assert (p2["healthMode"], p2["ch2oCleaningStatus"], p2["pm2p5CleaningStatus"]) == ("1", "1", "1")

    # Lowering temperature must also keep all 3 health flags at '1'.
    await dev.settings_command({"tempSel": 20}).send()
    _, _, p3, _ = hon.send_command.await_args.args
    assert p3["tempSel"] == 20
    assert (p3["healthMode"], p3["ch2oCleaningStatus"], p3["pm2p5CleaningStatus"]) == ("1", "1", "1")


@pytest.mark.asyncio
async def test_fixed_health_mode_not_promoted_on_non_ac():
    non_ac = {**APPLIANCE_AC, "applianceTypeName": "WM", "applianceTypeId": 1}
    dev, _ = await _make_device(_ac_commands(_fixed("0")), appliance=non_ac)
    assert isinstance(dev.commands["settings"].parameters["healthMode"], HonParameterFixed)
    assert isinstance(dev.commands["settings"].parameters["ch2oCleaningStatus"], HonParameterFixed)
    assert isinstance(dev.commands["settings"].parameters["pm2p5CleaningStatus"], HonParameterFixed)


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

    dev.settings_command({"tempSel": 25})
    assert mute_sw.is_on is True
    mute_bs.coordinator_update()
    assert mute_bs.is_on is True


@pytest.mark.asyncio
async def test_swing_modes_omit_unsupported_horizontal_axis():
    """ACs with fixed windDirectionHorizontal must only expose off and vertical swing."""
    dev, hon = await _make_device(_ac_commands(_fixed("0"), horiz_schema=_fixed("0"), vert_schema=_enum([2, 4, 5, 6, 7, 8], "5")))
    ent = _make_climate(dev)
    assert ent._attr_swing_modes == [SWING_OFF, SWING_VERTICAL]
    assert ent._attr_supported_features & ClimateEntityFeature.SWING_MODE

    await ent.async_set_swing_mode(SWING_VERTICAL)
    _, _, params, _ = hon.send_command.await_args.args
    assert params["windDirectionVertical"] == "8"
    assert params["windDirectionHorizontal"] == "0"


@pytest.mark.asyncio
async def test_swing_modes_include_all_axes_when_both_motorized():
    dev, _ = await _make_device(
        _ac_commands(_enum([0, 1], "0"), horiz_schema=_enum([0, 3, 4, 5, 6, 7], "0"), vert_schema=_enum([2, 4, 5, 6, 7, 8], "5"))
    )
    ent = _make_climate(dev)
    assert ent._attr_swing_modes == [SWING_OFF, SWING_BOTH, SWING_VERTICAL, SWING_HORIZONTAL]
    assert ent._attr_supported_features & ClimateEntityFeature.SWING_MODE


@pytest.mark.asyncio
async def test_swing_feature_disabled_when_neither_axis_motorized():
    dev, _ = await _make_device(_ac_commands(_fixed("0"), horiz_schema=_fixed("0"), vert_schema=_fixed("5")))
    ent = _make_climate(dev)
    assert ent._attr_swing_modes == [SWING_OFF]
    assert not (ent._attr_supported_features & ClimateEntityFeature.SWING_MODE)
