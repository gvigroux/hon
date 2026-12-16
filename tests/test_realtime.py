"""The real-time channel updates the appliances between polls and never stands in their way."""
import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.hon import device as device_module, realtime
from custom_components.hon.device import CYCLE_END_DELAY, PUSH_GRACE, HonDevice
from custom_components.hon.realtime import RETRY_MAX, RETRY_MIN, HonRealtime, parse_parameters

MAC = "00-00-00-00-00-01"
STATUS = f"haier/things/{MAC}/event/appliancestatus/update"
PRESENCE = f"$aws/events/presence/disconnected/{MAC}"


def _message(**values):
    return json.dumps({"parameters": [{"parName": k, "parNewVal": v} for k, v in values.items()]}).encode()


RUNNING = _message(currentCycleTime="9676", remainingTimeMM="1")
FINISHED = _message(machMode="7", currentCycleTime="0", remainingTimeMM="0", currentWaterUsed="0.00",
                    prPhase="5", currentElectricityUsed="0.00000")


@pytest.fixture
def clock(monkeypatch):
    now = MagicMock(value=1000.0)
    monkeypatch.setattr(device_module.time, "monotonic", lambda: now.value)
    return now


def _device(type_id=9, type_name="DW", **parameters):
    hon = MagicMock(appliances=[])
    hon.load_statistics = AsyncMock(return_value={})
    hon.load_maintenance = AsyncMock(return_value={})
    device = HonDevice(hon, MagicMock(), {
        "brand": "candy", "applianceTypeName": type_name, "applianceTypeId": type_id, "macAddress": MAC,
        "modelName": "M", "applianceModelId": "1", "serialNumber": "S", "fwVersion": "1.0.0",
    })
    device._attributes = {"parameters": parameters}
    return device


def _context(**values):
    return {"shadow": {"parameters": {k: {"parNewVal": v} for k, v in values.items()}}}


def _realtime(device):
    coordinator = MagicMock(device=device, async_request_refresh=AsyncMock())
    hon = MagicMock()
    hon.get_coordinator = lambda mac: coordinator if mac == MAC else None
    hass = MagicMock()
    hass.async_create_task = lambda coro: coro.close()
    return HonRealtime(hass, hon), coordinator


@pytest.mark.parametrize("payload", [b"", b"\xff", b"not json", b"[]", b'{"parameters": null}', b'{"parameters": [{}]}', b'{"parameters": [1]}'])
def test_unreadable_payload_is_ignored(payload):
    device = _device(machMode="2")
    channel, coordinator = _realtime(device)
    channel.handle_message(STATUS, MAC, payload)
    assert parse_parameters(payload) == {}
    coordinator.async_update_listeners.assert_not_called()
    coordinator.async_request_refresh.assert_not_called()
    assert device.attributes == {"parameters": {"machMode": "2"}}


def test_parameter_without_a_value_is_skipped():
    assert parse_parameters(_message(prPhase=None, machMode="2")) == {"machMode": "2"}


def test_progress_only_updates_the_entities():
    device = _device(machMode="2", remainingTimeMM="2", prPhase="4")
    channel, coordinator = _realtime(device)
    channel.handle_message(STATUS, MAC, RUNNING)
    assert device.get("remainingTimeMM") == "1"
    assert device.get("prPhase") == "4"
    coordinator.async_update_listeners.assert_called_once()
    coordinator.async_request_refresh.assert_not_called()
    coordinator.async_set_updated_data.assert_not_called()


def test_ac_temperature():
    device = _device(11, "AC", machMode="1", tempIndoor="19.50")
    channel, coordinator = _realtime(device)
    channel.handle_message(STATUS, MAC, _message(tempIndoor="20.00"))
    assert device.getFloat("tempIndoor") == 20
    coordinator.async_update_listeners.assert_called_once()


def test_mode_change_reads_the_context_before_updating_the_entities():
    device = _device(machMode="4", remainingTimeMM="1")
    channel, coordinator = _realtime(device)
    channel.handle_message(STATUS, MAC, FINISHED)
    assert device.get("machMode") == "7"
    coordinator.async_request_refresh.assert_called_once()
    coordinator.async_update_listeners.assert_not_called()


def test_presence_refreshes():
    channel, coordinator = _realtime(_device())
    channel.handle_message(PRESENCE, MAC, b"{}")
    coordinator.async_request_refresh.assert_called_once()


@pytest.mark.parametrize("mac", [None, "00-00-00-00-00-99"])
def test_unknown_appliance_is_ignored(mac):
    channel, coordinator = _realtime(_device())
    channel.handle_message(STATUS, mac, RUNNING)
    channel.handle_message(PRESENCE, mac, b"{}")
    coordinator.async_update_listeners.assert_not_called()
    coordinator.async_request_refresh.assert_not_called()


def test_an_entity_error_does_not_escape():
    channel, coordinator = _realtime(_device())
    coordinator.async_update_listeners.side_effect = ValueError("boom")
    channel.handle_message(STATUS, MAC, RUNNING)


@pytest.mark.asyncio
async def test_poll_started_before_a_push_does_not_bring_the_old_value_back(clock):
    device = _device(machMode="2", remainingTimeMM="1")

    async def slow_read(_):
        clock.value += PUSH_GRACE + 5
        device.apply_push({"machMode": "7"})
        clock.value += PUSH_GRACE + 5
        return _context(machMode="2", remainingTimeMM="0")

    device._hon.async_get_context = slow_read
    await device.load_context()
    assert device.get("machMode") == "7"
    assert device.get("remainingTimeMM") == "0"


@pytest.mark.asyncio
async def test_later_poll_wins(clock):
    device = _device(machMode="2")
    device.apply_push({"machMode": "7"})
    device._hon.async_get_context = AsyncMock(side_effect=lambda _: _context(machMode="1"))
    await device.load_context()
    assert device.get("machMode") == "7"
    clock.value += PUSH_GRACE
    await device.load_context()
    assert device.get("machMode") == "1"


@pytest.mark.asyncio
async def test_change_made_in_home_assistant_after_the_push_is_kept(clock):
    device = _device(11, "AC", tempSel="21")
    device.apply_push({"tempSel": "22"})
    device.set("tempSel", 23)
    device._hon.async_get_context = AsyncMock(return_value=_context(tempSel="23"))
    await device.load_context()
    assert device.get("tempSel") == "23"


@pytest.mark.asyncio
@pytest.mark.parametrize("context", [None, {}, {"shadow": {"parameters": {}}}])
async def test_empty_context_keeps_the_recent_push(clock, context):
    device = _device(machMode="2")
    device.apply_push({"machMode": "7"})
    device._hon.async_get_context = AsyncMock(return_value=context)
    await device.load_context()
    assert device.get("machMode") == "7"


@pytest.mark.asyncio
async def test_sticky_value_wins_over_the_push(clock):
    device = _device(11, "AC", echoStatus="0")
    device.set_sticky("echoStatus", "1")
    assert device.apply_push({"echoStatus": "0"}) is False
    assert device.get("echoStatus") == "1"
    device._hon.async_get_context = AsyncMock(return_value=_context(echoStatus="0"))
    await device.load_context()
    assert device.get("echoStatus") == "1"


@pytest.mark.asyncio
@pytest.mark.parametrize("type_id, type_name, refreshed", [(9, "DW", True), (1, "WM", False)])
async def test_mode_4_is_part_of_the_cycle_only_on_a_dishwasher(clock, type_id, type_name, refreshed):
    device = _device(type_id, type_name)

    async def poll(mode):
        device._attributes = {"parameters": {"machMode": mode}}
        await device.refresh_slow_data()

    await poll("4")
    await poll("7")
    clock.value += CYCLE_END_DELAY
    await poll("7")
    assert device._hon.load_statistics.await_count == int(refreshed)


@pytest.mark.asyncio
async def test_drying_does_not_refresh_before_the_end(clock):
    device = _device()
    for mode in ("2", "4"):
        device._attributes = {"parameters": {"machMode": mode}}
        await device.refresh_slow_data()
        clock.value += CYCLE_END_DELAY
    await device.refresh_slow_data()
    device._hon.load_statistics.assert_not_awaited()


def test_only_useful_topics():
    hon = MagicMock(appliances=[
        {"macAddress": MAC, "topics": {"subscribe": [STATUS, PRESENCE, f"haier/things/{MAC}/event/discovery/update", "x/presignedurl"]}},
        {"macAddress": "00-00-00-00-00-02"},
        {"macAddress": "00-00-00-00-00-03", "topics": None},
    ])
    assert HonRealtime(MagicMock(), hon).topics() == {STATUS: MAC, PRESENCE: MAC}


class Broker:
    """Stands in for paho: every client answers the connection with the next result."""

    def __init__(self, monkeypatch, *answers):
        self.answers, self.clients, self.signatures, self.sleeps = list(answers), [], [], []
        self.waiting = asyncio.Event()
        loop = asyncio.get_running_loop()
        hass = MagicMock(loop=loop)

        async def job(target, *args):
            return target(*args)

        hass.async_add_executor_job = job
        numbers = iter(range(1, 100))
        hon = MagicMock(appliances=[{"macAddress": MAC, "topics": {"subscribe": [STATUS]}}])
        hon.async_get_mqtt_signature = AsyncMock(side_effect=lambda: f"signature {next(numbers)}")
        self.channel = HonRealtime(hass, hon)
        self.channel._create_client = self.create
        self.real_sleep = real_sleep = asyncio.sleep

        async def sleep(delay):
            self.sleeps.append(delay)
            if not self.answers:
                self.waiting.set()
                await asyncio.Event().wait()
            await real_sleep(0)

        monkeypatch.setattr(realtime.asyncio, "sleep", sleep)

    def create(self, signature):
        self.signatures.append(signature)
        client, answer = MagicMock(), self.answers.pop(0)
        self.clients.append(client)

        def start():
            if answer == "silent":
                return
            client.on_connect(client, None, None, MagicMock(is_failure=answer == "refused"), None)
            if answer == "dropped":
                client.on_disconnect(client, None, None, None, None)
            if answer == "open":
                self.waiting.set()

        client.loop_start.side_effect = start
        if answer == "unreachable":
            client.connect.side_effect = OSError("no route")
        return client

    async def run(self):
        task = asyncio.create_task(self.channel.run())
        async with asyncio.timeout(5):
            await self.waiting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert asyncio.all_tasks() == {asyncio.current_task()}
        for client in self.clients:
            client.disconnect.assert_called_once()
            client.loop_stop.assert_called_once()


@pytest.mark.asyncio
async def test_dropped_connection_comes_back_with_new_credentials(monkeypatch):
    broker = Broker(monkeypatch, "dropped", "open")
    await broker.run()
    assert broker.signatures == ["signature 1", "signature 2"]
    assert broker.sleeps == [RETRY_MIN]
    broker.clients[1].subscribe.assert_called_once_with(STATUS)


@pytest.mark.asyncio
async def test_failed_connections_back_off_and_a_good_one_resets_it(monkeypatch):
    broker = Broker(monkeypatch, *["refused", "unreachable"] * 4, "dropped", "refused")
    await broker.run()
    assert broker.sleeps[:8] == [30, 60, 120, 240, 480, RETRY_MAX, RETRY_MAX, RETRY_MAX]
    assert broker.sleeps[8:] == [RETRY_MIN, RETRY_MIN * 2]
    broker.clients[0].subscribe.assert_not_called()


@pytest.mark.asyncio
async def test_no_answer_ends_the_attempt(monkeypatch):
    monkeypatch.setattr(realtime, "CONNECT_TIMEOUT", 0.01)
    broker = Broker(monkeypatch, "silent", "open")
    await broker.run()
    assert broker.sleeps == [RETRY_MIN]


@pytest.mark.asyncio
async def test_missing_signature_makes_no_client(monkeypatch):
    broker = Broker(monkeypatch)
    broker.channel._hon.async_get_mqtt_signature = AsyncMock(return_value=None)
    await broker.run()
    assert broker.clients == []
    assert broker.sleeps == [RETRY_MIN]


@pytest.mark.asyncio
async def test_messages_reach_the_event_loop(monkeypatch):
    broker = Broker(monkeypatch, "open")
    broker.channel.handle_message = MagicMock()
    task = asyncio.create_task(broker.channel.run())
    await broker.waiting.wait()
    client = broker.clients[0]
    await asyncio.to_thread(client.on_message, client, None, MagicMock(topic=STATUS, payload=RUNNING))
    await broker.real_sleep(0)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    broker.channel.handle_message.assert_called_once_with(STATUS, MAC, RUNNING)
