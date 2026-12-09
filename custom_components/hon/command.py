#All credits to https://github.com/Andre0512/pyhOn
from .parameter import HonParameterFixed, HonParameterEnum, HonParameterRange, HonParameterProgram

import logging
_LOGGER = logging.getLogger(__name__)

class HonCommand:
    def __init__(self, name, attributes, connector, device, multi=None, program=""):
        self._connector = connector
        self._device = device
        self._name = name
        self._multi = multi or {}
        self._program = program
        self._description = attributes.get("description", "")
        self._parameters = self._create_parameters(attributes.get("parameters", {}))
        self._ancillary_parameters = self._create_parameters(attributes.get("ancillaryParameters", {}))

    def __repr__(self):
        return f"{self._name} command"

    def _create_parameters(self, parameters):
        result = {}
        for parameter, attributes in parameters.items():
            # Some Haier AC models (e.g. AS25TAEHRA-THC / AS35TAEHRA-THC) report
            # healthMode (and its firmware-linked ch2oCleaningStatus /
            # pm2p5CleaningStatus flags) as fixedValue='0' in the retrieve schema
            # even though the hardware and /commands/v1/send accept '1'/'0'. If
            # ch2oCleaningStatus/pm2p5CleaningStatus stay '0' on subsequent
            # settings commands, the AC firmware turns Health Mode back off.
            # Promote all three to enums on settings/startProgram while keeping
            # stopProgram fixed at '0'.
            if (
                parameter in ("healthMode", "ch2oCleaningStatus", "pm2p5CleaningStatus")
                and attributes.get("typology") == "fixed"
                and str(attributes.get("fixedValue", "0")) == "0"
                and self._device.appliance_type == "AC"
                and self._name in ("settings", "startProgram")
            ):
                attributes = {
                    **attributes,
                    "typology": "enum",
                    "defaultValue": "0",
                    "enumValues": ["0", "1"],
                }
            match attributes.get("typology"):
                case "range":
                    result[parameter] = HonParameterRange(parameter, attributes)
                case "enum":
                    result[parameter] = HonParameterEnum(parameter, attributes)
                case "fixed":
                    result[parameter] = HonParameterFixed(parameter, attributes)
        if self._multi:
            result["program"] = HonParameterProgram("program", self)
        return result

    @property
    def parameters(self):
        return self._parameters

    @property
    def ancillary_parameters(self):
        return {key: parameter.value for key, parameter in self._ancillary_parameters.items()}

    async def send(self):
        parameters = {name: parameter.value for name, parameter in self._parameters.items()}
        return await self._connector.send_command(self._device, self._name, parameters, self.ancillary_parameters)

    def get_programs(self):
        return self._multi

    def set_program(self, program):
        self._multi[program]._multi = self._multi
        self._device.commands[self._name] = self._multi[program]
    
    def _get_settings_keys(self, command=None):
        command = command or self
        keys = []
        for key, parameter in command._parameters.items():
            if isinstance(parameter, HonParameterFixed):
                continue
            if key not in keys:
                keys.append(key)
        return keys

    @property
    def setting_keys(self):
        if not self._multi:
            return self._get_settings_keys()
        result = [key for cmd in self._multi.values() for key in self._get_settings_keys(cmd)]
        return list(set(result + ["program"]))

    @property
    def settings(self):
        """Parameters with typology enum and range"""
        if not self._multi:
            return {
                key: parameter
                for key, parameter in self._parameters.items()
                if not isinstance(parameter, HonParameterFixed)
            }

        result = {}
        for key in self.setting_keys:
            parameter = self._parameters.get(key)
            if parameter is None:
                for command in self._multi.values():
                    parameter = command.parameters.get(key)
                    if parameter is not None:
                        break
            if parameter is not None:
                result[key] = parameter
        return result

    def dump(self):
        text = ""
        example = "{"
        for key, parameter in self._parameters.items():
            if isinstance(parameter, HonParameterFixed) or key == "program":
                continue
            text += f"""{parameter.dump()}
"""
            example += f"\'{key}\':{parameter.default},"
        example = example[:-1] + "}"
        return text, example
