"""The climate entity and the temperature/humidity sensors of an appliance the hOn
cloud reports as DISCONNECTED are unavailable, so stale readings are not shown."""
import copy
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.hon.climate import HonClimateEntity
from custom_components.hon.device import HonDevice
from custom_components.hon.sensor import HonBaseHumidity, HonBaseTemperature

from test_hw_water_heater import _range

def _ac_parameters(**overrides):
    return {
        "tempSel": _range(16, 30, 1, 22),
        "windSpeed": {"typology": "enum", "enumValues": [1, 2, 3, 5], "defaultValue": "5"},
        "onOffStatus": {"typology": "fixed", "fixedValue": "1"},
        "humiditySel": {"typology": "fixed", "fixedValue": "30"},
        **overrides,
    }


# Same shape as a real Haier AC command payload: settings wrapped in setParameters,
# a multi-program startProgram. Readings (tempIndoor, tempOutdoor, humidityIndoor)
# are in none of the commands.
AC_COMMANDS = {
    "applianceModel": {},
    "options": {},
    "dictionaryId": "x",
    "settings": {
        "setParameters": {"parameters": _ac_parameters()},
        "setConfig": {"parameters": {"httpEndpoint": {"typology": "fixed"}}},
    },
    "stopProgram": {"parameters": _ac_parameters(onOffStatus={"typology": "fixed", "fixedValue": "0"})},
    "startProgram": {
        "PROGRAMS.AC.IOT_COOL": {"parameters": _ac_parameters()},
        "PROGRAMS.AC.IOT_HUMID_SUMMER": {"parameters": _ac_parameters(tempSel={"typology": "fixed", "fixedValue": "25"})},
    },
}

# A washer's temp is the selected wash temperature, a startProgram parameter only.
WASHER_COMMANDS = {
    "applianceModel": {},
    "options": {},
    "dictionaryId": "x",
    "startProgram": {
        "PROGRAMS.WM.COTTONS": {"parameters": {"temp": _range(0, 90, 10, 40)}},
        "PROGRAMS.WM.SYNTHETICS": {"parameters": {"temp": _range(0, 60, 10, 40)}},
    },
}

AC_APPLIANCE = {
    "brand": "haier",
    "applianceTypeName": "AC",
    "applianceTypeId": 1,
    "macAddress": "aa-bb-cc-dd-ee-ff",
    "modelName": "AS35",
    "applianceModelId": "1",
    "serialNumber": "S",
    "fwVersion": "1.0",
    "connectivity": ["WIFI"],
    "nickName": "Living room AC",
}

AC_PARAMETERS = {
    "tempSel": "24",
    "tempIndoor": "22.5",
    "tempOutdoor": "8",
    "humidityIndoor": "45",
    "windSpeed": "5",
    "onOffStatus": "1",
    "machMode": "1",
}

CONNECTION_STATES = {
    "connected": {"lastConnEvent": {"category": "CONNECTED"}},
    "disconnected": {"lastConnEvent": {"category": "DISCONNECTED"}},
    "unknown": {},
    "null": {"lastConnEvent": None},
}


async def _device(connection, parameters=None, commands=AC_COMMANDS):
    hon = MagicMock()
    hon.load_commands = AsyncMock(return_value=copy.deepcopy(commands))
    dev = HonDevice(hon, MagicMock(), AC_APPLIANCE)
    await dev.load_commands()
    dev._attributes = {
        "parameters": dict(AC_PARAMETERS if parameters is None else parameters),
        **copy.deepcopy(CONNECTION_STATES[connection]),
    }
    return dev


def _coordinator(dev, last_update_success=True):
    coordinator = MagicMock()
    coordinator.device = dev
    coordinator.last_update_success = last_update_success
    return coordinator


@pytest.mark.parametrize(
    "connection, expected",
    [("connected", True), ("disconnected", False), ("unknown", True), ("null", True)],
)
@pytest.mark.asyncio
async def test_device_connected(connection, expected):
    dev = await _device(connection)
    assert dev.connected is expected


@pytest.mark.parametrize(
    "connection, expected",
    [("connected", True), ("disconnected", False), ("unknown", True), ("null", True)],
)
@pytest.mark.asyncio
async def test_entities_follow_connection(connection, expected):
    dev = await _device(connection)
    coordinator = _coordinator(dev)

    entities = [
        HonClimateEntity(MagicMock(), coordinator, MagicMock(), AC_APPLIANCE),
        HonBaseTemperature(MagicMock(), coordinator, MagicMock(), AC_APPLIANCE, "tempIndoor", "Indoor temperature"),
        HonBaseTemperature(MagicMock(), coordinator, MagicMock(), AC_APPLIANCE, "tempOutdoor", "Outdoor temperature"),
        HonBaseHumidity(MagicMock(), coordinator, MagicMock(), AC_APPLIANCE, "Indoor", "indoor"),
    ]
    for entity in entities:
        assert entity.available is expected, type(entity).__name__


@pytest.mark.asyncio
async def test_entities_unavailable_when_coordinator_fails():
    dev = await _device("connected")
    coordinator = _coordinator(dev, last_update_success=False)

    climate = HonClimateEntity(MagicMock(), coordinator, MagicMock(), AC_APPLIANCE)
    sensor = HonBaseTemperature(MagicMock(), coordinator, MagicMock(), AC_APPLIANCE, "tempIndoor", "Indoor temperature")
    assert climate.available is False
    assert sensor.available is False


@pytest.mark.parametrize(
    "key, expected",
    [("tempSel", True), ("humiditySel", True), ("windSpeed", True),
     ("tempIndoor", False), ("tempOutdoor", False), ("humidityIndoor", False)],
)
@pytest.mark.asyncio
async def test_is_setting(key, expected):
    dev = await _device("connected")
    assert dev.is_setting(key) is expected


@pytest.mark.parametrize("connection", ["connected", "disconnected"])
@pytest.mark.asyncio
async def test_setpoint_sensor_ignores_connection(connection):
    dev = await _device(connection)
    setpoint = HonBaseTemperature(MagicMock(), _coordinator(dev), MagicMock(), AC_APPLIANCE, "tempSel", "Selected temperature")
    assert setpoint.available is True


@pytest.mark.asyncio
async def test_washer_selected_temperature_ignores_connection():
    dev = await _device("disconnected", parameters={"temp": "40"}, commands=WASHER_COMMANDS)
    sensor = HonBaseTemperature(MagicMock(), _coordinator(dev), MagicMock(), AC_APPLIANCE, "temp", "Temperature")
    assert dev.is_setting("temp") is True
    assert sensor.available is True


@pytest.mark.asyncio
async def test_humidity_setpoint_ignores_connection():
    commands = copy.deepcopy(AC_COMMANDS)
    commands["settings"]["setParameters"]["parameters"]["humidityZ1"] = _range(30, 80, 5, 50)
    dev = await _device("disconnected", parameters={"humidityZ1": "50"}, commands=commands)
    sensor = HonBaseHumidity(MagicMock(), _coordinator(dev), MagicMock(), AC_APPLIANCE)
    assert sensor.available is True


@pytest.mark.asyncio
async def test_climate_publishes_availability_while_watcher_runs():
    dev = await _device("connected")
    climate = HonClimateEntity(MagicMock(), _coordinator(dev), MagicMock(), AC_APPLIANCE)
    climate.async_write_ha_state = MagicMock()
    climate._watcher = MagicMock()

    dev._attributes["lastConnEvent"] = {"category": "DISCONNECTED"}
    climate._handle_coordinator_update()

    climate.async_write_ha_state.assert_called_once()
    assert climate.available is False
