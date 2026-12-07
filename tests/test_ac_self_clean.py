"""AC Self Clean / Steri Clean 56 must be sent as a named startProgram."""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.hon.hon import HonConnection


class _Response:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self):
        return {"payload": {"resultCode": "0"}}


def _connection(monkeypatch):
    monkeypatch.setattr(HonConnection, "_headers", property(lambda self: {}))
    hon = HonConnection.__new__(HonConnection)
    hon._mobile_id = "test"
    hon._ensure_session = AsyncMock()
    hon._session = MagicMock()
    hon._session.post = MagicMock(return_value=_Response())
    return hon


def _device(appliance_type):
    device = MagicMock()
    device.mac_address = "aa-bb-cc-dd-ee-ff"
    device.commands_options = {}
    device.appliance_type = appliance_type
    return device


def _sent(hon):
    return hon._session.post.call_args.kwargs["json"]


@pytest.mark.asyncio
@pytest.mark.parametrize("program", ["iot_self_clean", "iot_self_clean_56"])
async def test_ac_self_clean_sends_program_name(monkeypatch, program):
    hon = _connection(monkeypatch)
    params = {"program": program, "selfCleaningStatus": "1", "machMode": "2", "onOffStatus": "1"}

    assert await hon.send_command(_device("AC"), "startProgram", params, {"programFamily": "[maintenance|health]"})

    sent = _sent(hon)
    assert sent["programName"] == f"PROGRAMS.AC.{program.upper()}"
    assert sent["attributes"]["prStr"] == sent["programName"]


@pytest.mark.asyncio
async def test_ac_mode_programs_are_unchanged(monkeypatch):
    hon = _connection(monkeypatch)

    assert await hon.send_command(_device("AC"), "startProgram", {"program": "iot_cool"}, {})

    sent = _sent(hon)
    assert "programName" not in sent
    assert "prStr" not in sent["attributes"]
