"""AC cleaning programs must start with the program's default values, as the hOn app does."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.hon.command import HonCommand
from custom_components.hon.device import HonDevice


def _program(clean56):
    return {
        "parameters": {
            "machMode": {"typology": "fixed", "fixedValue": "2"},
            "selfCleaning56Status": {"typology": "fixed", "fixedValue": "1" if clean56 else "0"},
            "tempSel": {"typology": "range", "defaultValue": "22", "minimumValue": "16", "maximumValue": "30", "incrementValue": "1"},
            "windDirectionVertical": {"typology": "enum", "defaultValue": "5", "enumValues": [2, 4, 5, 6, 7, 8]},
            "echoStatus": {"typology": "range", "defaultValue": "0", "minimumValue": "0", "maximumValue": "1", "incrementValue": "1"},
        },
        "ancillaryParameters": {},
    }


def _cool():
    return {
        "parameters": {
            "machMode": {"typology": "fixed", "fixedValue": "1"},
            "tempSel": {"typology": "range", "defaultValue": "22", "minimumValue": "16", "maximumValue": "30", "incrementValue": "1"},
            "windDirectionVertical": {"typology": "enum", "defaultValue": "5", "enumValues": [2, 4, 5, 6, 7, 8]},
            "echoStatus": {"typology": "range", "defaultValue": "0", "minimumValue": "0", "maximumValue": "1", "incrementValue": "1"},
        },
        "ancillaryParameters": {},
    }


CURRENT = {"tempSel": "25", "windDirectionVertical": "7", "echoStatus": "1"}


def _device():
    device = HonDevice.__new__(HonDevice)
    device._appliance = {"applianceTypeName": "AC"}
    device._attributes = {"parameters": dict(CURRENT)}
    device._sticky_parameters = {}
    device._commands = {}
    multi = {}
    for name, attrs in (("iot_cool", _cool()), ("iot_self_clean", _program(False)), ("iot_self_clean_56", _program(True))):
        cmd = HonCommand("startProgram", attrs, None, device, multi=multi, program=name)
        multi[name] = cmd
        device._commands["startProgram"] = cmd
    return device


def _values(command):
    return {k: str(command.parameters[k].value) for k in ("tempSel", "windDirectionVertical", "echoStatus")}


def test_steri_clean_56_uses_program_defaults_not_current_values():
    device = _device()
    device.start_command("iot_cool")  # leaves current values in the shared parameter objects
    command = device.start_command("iot_self_clean_56")
    assert _values(command) == {"tempSel": "22", "windDirectionVertical": "5", "echoStatus": "0"}
    assert command.parameters["selfCleaning56Status"].value == "1"


def test_explicit_parameters_still_win_for_cleaning():
    command = _device().start_command("iot_self_clean", {"tempSel": "24"})
    assert _values(command)["tempSel"] == "24"


def test_mode_programs_keep_current_values():
    command = _device().start_command("iot_cool")
    assert _values(command) == CURRENT
