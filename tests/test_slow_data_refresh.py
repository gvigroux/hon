"""Statistics and maintenance are refreshed after a cycle and twice a day, not with every poll."""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.hon import device as device_module, sensor
from custom_components.hon.const import DOMAIN
from custom_components.hon.device import CYCLE_END_DELAY, SLOW_DATA_INTERVAL, SLOW_DATA_RETRY, HonDevice

MAC = "00-00-00-00-00-01"


def _appliance(type_id=9, type_name="DW", **extra):
    return {
        "brand": "candy", "applianceTypeName": type_name, "applianceTypeId": type_id, "macAddress": MAC,
        "modelName": "M", "applianceModelId": "1", "serialNumber": "S", "fwVersion": "1.0.0", **extra,
    }


@pytest.fixture
def clock(monkeypatch):
    now = MagicMock(value=1000.0)
    monkeypatch.setattr(device_module.time, "monotonic", lambda: now.value)
    return now


def _device(appliance=None):
    hon = MagicMock(appliances=[])
    hon.load_statistics = AsyncMock(return_value={"programsCounter": 2})
    hon.load_maintenance = AsyncMock(return_value={"counter": 1})
    device = HonDevice(hon, MagicMock(), appliance or _appliance())
    device._statistics = {"programsCounter": 1}
    return device, hon


async def _poll(device, mode):
    device._attributes = {"parameters": {"machMode": mode}}
    await device.refresh_slow_data()


@pytest.mark.asyncio
async def test_refreshes_once_after_a_cycle(clock):
    device, hon = _device()
    for mode in ("1", "2", "3", "2", "7"):
        await _poll(device, mode)
    hon.load_statistics.assert_not_awaited()
    clock.value += CYCLE_END_DELAY
    await _poll(device, "7")
    await _poll(device, "7")
    hon.load_statistics.assert_awaited_once()
    assert device.get("statistics.programsCounter") == 2
    assert device.get("maintenance.counter") == 1


@pytest.mark.asyncio
async def test_refreshes_twice_a_day(clock):
    device, hon = _device()
    clock.value += SLOW_DATA_INTERVAL
    await _poll(device, "1")
    hon.load_statistics.assert_awaited_once()


@pytest.mark.asyncio
async def test_ac_dry_mode_is_not_a_cycle(clock):
    device, hon = _device(_appliance(11, "AC"))
    await _poll(device, "2")
    await _poll(device, "4")
    clock.value += CYCLE_END_DELAY
    await _poll(device, "4")
    hon.load_statistics.assert_not_awaited()


@pytest.mark.asyncio
async def test_failure_keeps_the_old_data_and_retries(clock):
    device, hon = _device()
    hon.load_maintenance.side_effect = RuntimeError("boom")
    clock.value += SLOW_DATA_INTERVAL
    await _poll(device, "1")
    assert device.get("statistics.programsCounter") == 1
    hon.load_maintenance.side_effect = None
    clock.value += SLOW_DATA_RETRY
    await _poll(device, "1")
    assert device.get("statistics.programsCounter") == 2


@pytest.mark.asyncio
async def test_empty_answer_keeps_the_old_data(clock):
    device, hon = _device()
    hon.load_statistics.return_value = {}
    clock.value += SLOW_DATA_INTERVAL
    await _poll(device, "1")
    assert device.get("statistics.programsCounter") == 1


@pytest.mark.asyncio
async def test_appliance_dates_follow_the_reloaded_list(clock):
    device, hon = _device(_appliance(11, "AC", lastSelfClean="old"))
    hon.appliances = [_appliance(11, "AC", lastSelfClean="new")]
    await _poll(device, "4")
    assert device.get("lastSelfClean") == "new"
    hon.appliances = []
    await _poll(device, "4")
    assert device.get("lastSelfClean") == "new"


@pytest.mark.asyncio
async def test_maintenance_sensors_show_the_overdue_cycles(clock):
    device, hon = _device()
    device._attributes = {"parameters": {}, "lastConnEvent": None}
    device._maintenance = {"filterCleaning": {"tot": 100, "count": 383, "remaining": -283, "percentage": 383}, "tabs": 0}
    coordinator = MagicMock(device=device, async_request_refresh=AsyncMock())
    hon.appliances = [_appliance(nickName="Device")]
    hon.async_get_coordinator = AsyncMock(return_value=coordinator)
    added = []
    await sensor.async_setup_entry(MagicMock(data={DOMAIN: {"u": hon}}), MagicMock(unique_id="u"), added.extend)
    found = [entity for entity in added if isinstance(entity, sensor.HonBaseMaintenance)]
    assert [entity._attr_name for entity in found] == ["Device Filter cleaning due in"]
    assert found[0]._attr_native_value == -283
    assert found[0]._attr_extra_state_attributes == {"cycles_since_cleaning": 383, "cleaning_interval": 100}
