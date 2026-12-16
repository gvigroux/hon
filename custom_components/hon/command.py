#All credits to https://github.com/Andre0512/pyhOn
from .parameter import HonParameterFixed, HonParameterEnum, HonParameterRange, HonParameterProgram

import logging
_LOGGER = logging.getLogger(__name__)

class HonCommand:
    def __init__(self, name, attributes, connector, device, multi=None, program="", program_name=None):
        self._connector = connector
        self._device = device
        self._name = name
        self._multi = multi or {}
        self._program = program
        self._program_name = program_name
        self._description = attributes.get("description", "")
        self._remaining_times = attributes.get("remainingTimes", {})
        self._parameters = self._create_parameters(attributes.get("parameters", {}))
        self._ancillary_parameters = self._create_parameters(attributes.get("ancillaryParameters", {}))

    def __repr__(self):
        return f"{self._name} command"

    def _create_parameters(self, parameters):
        result = {}
        for parameter, attributes in parameters.items():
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

    async def send_program(self):
        """Start the program with the same payload as the hOn app."""
        parameters = {
            name: parameter.value
            for name, parameter in self._parameters.items()
            if not isinstance(parameter, HonParameterProgram) and not parameter.is_empty
        }
        ancillary = {
            name: parameter.value
            for name, parameter in self._ancillary_parameters.items()
            if not isinstance(parameter, HonParameterProgram)
        }
        return await self._connector.send_command(self._device, self._name, parameters, ancillary, self._program_name)

    def reset(self):
        """Set every parameter back to the default of the program."""
        for parameter in self._parameters.values():
            if isinstance(parameter, (HonParameterRange, HonParameterEnum)) and not isinstance(parameter, HonParameterProgram):
                parameter.reset()

    def estimated_minutes(self, soil_level=None):
        """Duration with the current options, from the same table as the hOn app."""
        values = {key: str(parameter.value) for key, parameter in self._parameters.items()}
        minutes = self._remaining_times.get("dirtyLevel", {}).get(soil_level or values.get("dirtyLevel"))
        # The table has no clear value for the cycles with steam
        if minutes is None or values.get("steamLevel", "0") != "0":
            return None
        for key, times in self._remaining_times.items():
            if key not in ("dirtyLevel", "steamLevel"):
                minutes += times.get("wash", {}).get(values.get(key), 0)
        return minutes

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
