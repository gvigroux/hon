"""Program selection, start / pause / stop buttons and dishwasher settings (Candy WM and DW)."""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from homeassistant.exceptions import HomeAssistantError

from custom_components.hon import button, number, select, switch
from custom_components.hon.const import DOMAIN
from custom_components.hon.device import HonDevice

MAC = "00-00-00-00-00-01"


def _fixed(value=None):
    return {"typology": "fixed", **({} if value is None else {"fixedValue": value})}


def _range(low, high, step, default):
    return {"typology": "range", "minimumValue": str(low), "maximumValue": str(high), "incrementValue": str(step), "defaultValue": str(default)}


def _enum(values, default):
    return {"typology": "enum", "enumValues": values, "defaultValue": default}


CUSTOM_WASH_TIMES = {
    "dirtyLevel": {"1": 77, "2": 107, "3": 117, "default": "77"},
    "prewash": {"wash": {"0": 0, "1": 20}, "dryTypeC": {"0": 0, "1": 15}},
    "spinSpeed": {"wash": {"0": -6, "400": 0, "1200": 0}},
    "steamLevel": {"steamType": {"1": 8, "2": 0}},
}
WM_COMMANDS = {
    "startProgram": {
        "PROGRAMS.WM_WD.MIX_AND_COLOUR_59": {
            "parameters": {
                "onOffStatus": _fixed("1"), "prCode": _fixed("12"), "prStr": _fixed(), "prewash": _range(0, 1, 1, 0),
                "hygiene": _fixed("0"), "delayTime": _range(0, 1410, 30, 0),
                "temp": _enum([0, 20, 30, 40], "40"), "spinSpeed": _enum([0, 400, 800, 1200], "1200"),
            },
            "ancillaryParameters": {"programFamily": _enum(["dashboard"], "[dashboard]")},
        },
        "PROGRAMS.WM_WD.IOT_WASH_100_CUSTOM_WASH": {
            "parameters": {
                "prCode": _fixed("4"), "dirtyLevel": _range(1, 3, 1, 1), "prewash": _range(0, 1, 1, 0), "steamLevel": _fixed("0"),
                "spinSpeed": _enum([0, 400, 1200], "1200"),
            },
            "remainingTimes": CUSTOM_WASH_TIMES,
        },
        "PROGRAMS.WM_WD.IOT_WASH_100_CUSTOM_WASH_STEAM": {
            "parameters": {"prCode": _fixed("4"), "dirtyLevel": _range(1, 3, 1, 1), "steamLevel": _fixed("2")},
            "remainingTimes": CUSTOM_WASH_TIMES,
        },
        "PROGRAMS.WM_WD.DRAIN_SPIN": {
            "parameters": {"onOffStatus": _fixed("1"), "prCode": _fixed("2"), "prewash": _fixed("0"), "spinSpeed": _enum([0, 1200], "1200")},
        },
    },
    "pauseProgram": {"parameters": {"pause": _fixed("1")}},
    "resumeProgram": {"parameters": {"pause": _fixed("0")}},
    "stopProgram": {"parameters": {"onOffStatus": _fixed("0")}},
}
DW_COMMANDS = {
    "startProgram": {
        "PROGRAMS.DW.ECO": {"parameters": {"prCode": _fixed("8"), "openDoor": _range(0, 1, 1, 0)}},
        "PROGRAMS.DW.IOT_VOICE_ECO": {"parameters": {"prCode": _fixed("8"), "openDoor": _range(0, 1, 1, 0)}},
    },
    "settings": {"setParameters": {"parameters": {
        "buzzerDisabled": _range(0, 1, 1, 0), "waterHard": _range(0, 7, 1, 4), "multiDosingLevelRA": _range(0, 6, 1, 4),
    }}},
}


async def _setup(type_id, type_name, commands, parameters, maintenance=None):
    appliance = {
        "brand": "candy", "applianceTypeName": type_name, "applianceTypeId": type_id, "macAddress": MAC, "modelName": "M",
        "applianceModelId": "1", "serialNumber": "S", "fwVersion": "1.0.0", "nickName": "Device",
    }
    hon = MagicMock(appliances=[appliance])
    hon.load_commands = AsyncMock(return_value={"applianceModel": {}, "options": {}, "dictionaryId": "x", **commands})
    hon.send_command = AsyncMock(return_value=True)
    hon.reset_maintenance = AsyncMock(return_value=True)
    device = HonDevice(hon, MagicMock(), appliance)
    await device.load_commands()
    device._attributes = {"parameters": parameters}
    device._maintenance = maintenance or {}
    coordinator = MagicMock(device=device, async_request_refresh=AsyncMock(), last_update_success=True)
    hon.async_get_coordinator = AsyncMock(return_value=coordinator)
    hass = MagicMock(data={DOMAIN: {"u": hon}})
    entry = MagicMock(unique_id="u")
    found = {}
    for platform in (button, number, select, switch):
        if platform is select:
            platform.translation.async_get_translations = AsyncMock(return_value={})
        added = []
        await platform.async_setup_entry(hass, entry, added.extend)
        for entity in added:
            entity.async_write_ha_state = MagicMock()
            found[f"{platform.__name__.split('.')[-1]}.{entity.name.removeprefix('Device ')}"] = entity
    return found, device, hon


def _washer(mode="1", remote="1", **kwargs):
    return _setup(1, "WM", WM_COMMANDS, {"machMode": mode, "remoteCtrValid": remote, "temp": "20"}, **kwargs)


@pytest.mark.asyncio
async def test_nothing_is_selected_at_start():
    found, _, hon = await _washer()
    assert found["select.Selected program"].current_option is None
    assert found["select.Selected program"].available
    for name in ("button.Start selected program", "select.Temperature option", "switch.Prewash option", "number.Start delay option"):
        assert not found[name].available


@pytest.mark.asyncio
async def test_start_sends_the_payload_of_the_app():
    found, device, hon = await _washer()
    await found["select.Selected program"].async_select_option("mix_and_colour_59")
    # The defaults of the program win over the last cycle (temp 20)
    assert found["select.Temperature option"].current_option == "40"
    await found["select.Temperature option"].async_select_option("30")
    await found["switch.Prewash option"].async_turn_on()
    await found["number.Start delay option"].async_set_native_value(60.0)
    hon.send_command.assert_not_awaited()
    await found["button.Start selected program"].async_press()
    hon.send_command.assert_awaited_once_with(
        device, "startProgram",
        {"onOffStatus": "1", "prCode": "12", "prewash": 1, "hygiene": "0", "delayTime": 60, "temp": "30", "spinSpeed": "1200"},
        {"programFamily": "[dashboard]"}, "PROGRAMS.WM_WD.MIX_AND_COLOUR_59",
    )


@pytest.mark.asyncio
async def test_options_follow_the_selected_program():
    found, _, _ = await _washer()
    program = found["select.Selected program"]
    await program.async_select_option("mix_and_colour_59")
    assert found["select.Spin speed option"].options == ["0", "400", "800", "1200"]
    assert "switch.Hygiene option" not in found
    await found["switch.Prewash option"].async_turn_on()
    await program.async_select_option("drain_spin")
    assert found["select.Spin speed option"].options == ["0", "1200"]
    assert not found["select.Temperature option"].available
    assert not found["switch.Prewash option"].available
    await program.async_select_option("mix_and_colour_59")
    assert found["switch.Prewash option"].is_on is False


@pytest.mark.asyncio
async def test_soil_level_sets_the_duration():
    found, _, hon = await _washer()
    program, soil = found["select.Selected program"], found["select.Soil level option"]
    assert not soil.available
    assert program.extra_state_attributes == {"estimated_minutes": None}
    await program.async_select_option("iot_wash_100_custom_wash")
    assert (soil.options, soil.current_option) == (["1", "2", "3"], "1")
    assert soil.extra_state_attributes == {"estimated_minutes": {"1": 77, "2": 107, "3": 117}}
    await soil.async_select_option("3")
    await found["switch.Prewash option"].async_turn_on()
    await found["select.Spin speed option"].async_select_option("0")
    assert program.extra_state_attributes == {"estimated_minutes": 131}
    assert soil.extra_state_attributes == {"estimated_minutes": {"1": 91, "2": 121, "3": 131}}
    await found["button.Start selected program"].async_press()
    assert hon.send_command.await_args.args[2]["dirtyLevel"] == 3
    await program.async_select_option("iot_wash_100_custom_wash_steam")
    assert soil.available
    assert program.extra_state_attributes == {"estimated_minutes": None}
    await program.async_select_option("drain_spin")
    assert not soil.available


@pytest.mark.asyncio
@pytest.mark.parametrize("mode, remote, expected", [("1", "1", True), ("1", "0", False), ("2", "1", False)])
async def test_start_needs_remote_control_and_an_idle_machine(mode, remote, expected):
    found, _, _ = await _washer(mode, remote)
    await found["select.Selected program"].async_select_option("drain_spin")
    assert found["button.Start selected program"].available is expected


@pytest.mark.asyncio
@pytest.mark.parametrize("mode, pause, resume, stop", [("1", False, False, False), ("2", True, False, True), ("3", False, True, True)])
async def test_pause_resume_stop_availability(mode, pause, resume, stop):
    found, _, _ = await _washer(mode)
    assert found["button.Pause program"].available is pause
    assert found["button.Resume program"].available is resume
    assert found["button.Stop program"].available is stop


@pytest.mark.asyncio
async def test_rejected_command_is_an_error():
    found, _, hon = await _washer("2")
    hon.send_command.return_value = False
    with pytest.raises(HomeAssistantError):
        await found["button.Pause program"].async_press()


@pytest.mark.asyncio
async def test_dishwasher_settings_keep_the_other_values():
    parameters = {"buzzerDisabled": "0", "waterHard": "2", "multiDosingLevelRA": "3", "machMode": "1"}
    found, device, hon = await _setup(9, "DW", DW_COMMANDS, parameters)
    assert "button.Pause program" not in found
    assert found["number.Water hardness"].native_value == 2
    assert (found["number.Rinse aid dose"].native_min_value, found["number.Rinse aid dose"].native_max_value) == (0, 6)
    assert found["switch.Buzzer"].is_on is True
    await found["switch.Buzzer"].async_turn_off()
    assert hon.send_command.await_args.args[2] == {"buzzerDisabled": 1, "waterHard": 2, "multiDosingLevelRA": 3}
    assert found["switch.Buzzer"].is_on is False
    await found["number.Water hardness"].async_set_native_value(5.0)
    assert hon.send_command.await_args.args[2] == {"buzzerDisabled": 1, "waterHard": 5, "multiDosingLevelRA": 3}


@pytest.mark.asyncio
async def test_voice_programs_are_not_listed():
    found, _, _ = await _setup(9, "DW", DW_COMMANDS, {"machMode": "1"})
    assert found["select.Selected program"].options == ["eco"]


@pytest.mark.asyncio
async def test_maintenance_reset():
    counter = {"tot": 100, "count": 383, "remaining": -283}
    found, device, hon = await _washer(maintenance={"filterCleaning": counter, "drumCleaning": counter})
    assert "button.Confirm drum cleaning" not in found
    await found["button.Confirm filter cleaning"].async_press()
    hon.reset_maintenance.assert_awaited_once_with(device, "filterCleaning")
    hon.reset_maintenance.return_value = False
    with pytest.raises(HomeAssistantError):
        await found["button.Confirm filter cleaning"].async_press()


@pytest.mark.asyncio
async def test_air_conditioner_gets_no_program_controls():
    commands = {"startProgram": {"PROGRAMS.AC.IOT_COOL": {"parameters": {"machMode": _fixed("1")}}},
                "settings": {"setParameters": {"parameters": {"machMode": _enum([0, 1, 2], "0"), "tempSel": _range(16, 30, 1, 22)}}}}
    found, _, _ = await _setup(11, "AC", commands, {"machMode": "1"})
    assert sorted(found) == ["button.Get programs details", "button.Get settings details"]
