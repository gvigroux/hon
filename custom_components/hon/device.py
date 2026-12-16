import logging
import time

from homeassistant.helpers.update_coordinator import (DataUpdateCoordinator,CoordinatorEntity)

from .const import DOMAIN, APPLIANCE_DEFAULT_NAME, APPLIANCE_TYPE
from .command import HonCommand
from .parameter import HonParameterFixed, HonParameterEnum

_LOGGER = logging.getLogger(__name__)

# Parameters whose value reported by the hOn cloud is unreliable: the appliance
# accepts the new value, but the cloud keeps reporting the old/invalid one
# (see issue #268 for echoStatus). Because every command re-sends the full
# parameter set from the last cloud state, the stale value would be sent again
# with the next command. For these keys the value chosen in Home Assistant is
# kept locally and wins over the cloud value.
STICKY_PARAMETERS = ("echoStatus",)

# Statistics and maintenance counters change once per cycle, so they are read
# again after a finished cycle and twice a day, not with every context refresh.
SLOW_DATA_INTERVAL = 12 * 3600
SLOW_DATA_RETRY = 3600
CYCLE_END_DELAY = 5 * 60
CYCLE_TYPES = (
    APPLIANCE_TYPE.WASHING_MACHINE,
    APPLIANCE_TYPE.WASH_DRYER,
    APPLIANCE_TYPE.TUMBLE_DRYER,
    APPLIANCE_TYPE.DISH_WASHER,
)
CYCLE_ACTIVE_MODES = ("2", "3", "9")
# On a dishwasher, mode 4 is drying with the door open. On the others it is a delayed start.
DISH_WASHER_ACTIVE_MODES = (*CYCLE_ACTIVE_MODES, "4")

# A value pushed in real time wins over a context read that started before it,
# or so shortly after it that the cloud may not have stored it yet.
PUSH_GRACE = 10

class HonDevice(CoordinatorEntity):
    def __init__(self, hon, coordinator, appliance) -> None:
        super().__init__(coordinator)

        self._hon           = hon
        self._coordinator   = coordinator
        self._appliance     = appliance
        self._brand         = appliance["brand"]
        self._type_name     = appliance["applianceTypeName"]
        self._type_id       = appliance["applianceTypeId"]
        self._name          = appliance.get("nickName", APPLIANCE_DEFAULT_NAME.get(str(self._type_id), "Device ID: " + str(self._type_id)))
        self._mac           = appliance["macAddress"]
        self._model         = appliance["modelName"]
        self._series        = appliance.get("series", "")
        self._model_id      = appliance["applianceModelId"]
        self._serial_number = appliance["serialNumber"]
        self._fw_version    = appliance["fwVersion"]

        self._commands              = {}
        self._appliance_model       = {}
        self._attributes            = {}
        self._statistics            = {}
        self._sticky_parameters     = {}
        self._maintenance           = {}
        self._slow_data_due         = time.monotonic() + SLOW_DATA_INTERVAL
        self._cycle_active          = False
        self._selected_program      = None
        self._pushed                = {}


    def __getitem__(self, item):
        if "." in item:
            result = self.data
            for key in item.split("."):
                if all([k in "0123456789" for k in key]) and type(result) is list:
                    result = result[int(key)]
                else:
                    result = result[key]
            return result
        else:
            if item in self.data:
                return self.data[item]
            if item in self.attributes["parameters"]:
                return self.attributes["parameters"].get(item)
            return self.appliance[item]

    def set_sticky(self, item, value):
        """Remember a locally chosen value for a parameter the cloud reports unreliably."""
        if item not in STICKY_PARAMETERS or value is None:
            return
        value = str(value)
        self._sticky_parameters[item] = value
        self._attributes.setdefault("parameters", {})[item] = value

    def _remember_sticky(self, parameters):
        for key in STICKY_PARAMETERS:
            if key in parameters:
                self.set_sticky(key, parameters[key])

    def _apply_sticky(self):
        if self._sticky_parameters:
            self._attributes.setdefault("parameters", {}).update(self._sticky_parameters)

    def set(self, item, value):
        if item in STICKY_PARAMETERS:
            self.set_sticky(item, value)
            return
        if item in self.data:
            self.data[item] = value
        elif item in self.attributes["parameters"]:
            self.attributes["parameters"][item] = value
        else: 
            self.appliance[item] = value
    
    def get(self, item, default=None):
        try:
            return self[item]
        except (KeyError, IndexError, TypeError):
            return default
    
    def getInt(self, item):
        return int(self.get(item,0))

    def getFloat(self, item):
        return float(self.get(item,0))

    def has(self, item, default=None):
        return self.get(item) != None

    @property
    def has_programs(self):
        """True for the appliances that run a program chosen by the user."""
        command = self._commands.get("startProgram")
        return self._type_id in CYCLE_TYPES and command is not None and bool(command.get_programs())

    @property
    def selected_program(self):
        return self._selected_program

    def select_program(self, program):
        """Choose the program of the start button. Nothing is sent to the appliance."""
        self._commands["startProgram"].set_program(program)
        self._commands["startProgram"].reset()
        self._selected_program = program

    def program_parameter(self, key):
        """Return a parameter of the selected program, or None when it can't be changed."""
        if self._selected_program is None:
            return None
        parameter = self._commands["startProgram"].get_programs()[self._selected_program].parameters.get(key)
        return None if isinstance(parameter, HonParameterFixed) else parameter

    def estimated_minutes(self, soil_level=None):
        if self._selected_program is None:
            return None
        return self._commands["startProgram"].get_programs()[self._selected_program].estimated_minutes(soil_level)

    async def start_selected_program(self):
        return await self._commands["startProgram"].get_programs()[self._selected_program].send_program()

    async def reset_maintenance(self, counter):
        if not await self._hon.reset_maintenance(self, counter):
            return False
        self._slow_data_due = time.monotonic()
        return True

    def program_positions(self):
        """Map each selector position to the names of the standard programs on it."""
        command = self._commands.get("startProgram")
        positions = {}
        for name, program in (command.get_programs() if command else {}).items():
            # Downloadable (iot_) programs reuse the position of a standard one
            position = program.parameters.get("prPosition")
            if position is None or name.startswith("iot_"):
                continue
            positions.setdefault(str(position.value), []).append(name)
        return positions

    def getProgramName(self):
        try:
            # Önce activity.attributes içinde ara
            activity = self._attributes.get("activity", {})
            if activity:
                program_name = activity.get("attributes", {}).get("programName")
                if program_name:
                    _LOGGER.debug(f"[{self._name}] Found program name in activity.attributes: {program_name}")
                    name = program_name.lower()
                    parts = name.split('.')
                    if len(parts) == 3:
                        return parts[2]
                    return name
            
            # Sonra direkt attributes içinde ara
            program_name = self._attributes.get("programName")
            if program_name:
                _LOGGER.debug(f"[{self._name}] Found program name in attributes: {program_name}")
                name = program_name.lower()
                parts = name.split('.')
                if len(parts) == 3:
                    return parts[2]
                return name
            
            # Sonra commandHistory içinde ara
            command_history = self._attributes.get("commandHistory", {})
            if command_history:
                command = command_history.get("command", {})
                program_name = command.get("programName")
                if program_name:
                    _LOGGER.debug(f"[{self._name}] Found program name in commandHistory: {program_name}")
                    name = program_name.lower()
                    parts = name.split('.')
                    if len(parts) == 3:
                        return parts[2]
                    return name
            
            _LOGGER.debug(f"[{self._name}] Program name not found in any location")
                
        except Exception as e:
            _LOGGER.warning(f"[{self._name}] Failed to get program name: {e}")
        
        return None

    """    
    async def load_context(self):
        data = await self._hon.async_get_context(self)
        #_LOGGER.warning(data)
        self._attributes = data
        for name, values in self._attributes.pop("shadow", {'NA': 0}).get("parameters").items():
            self._attributes.setdefault("parameters", {})[name] = values["parNewVal"]
    """
    def apply_push(self, parameters):
        """Merge values received in real time. Returns True when the machine mode changed."""
        mode = self.get("machMode")
        now = time.monotonic()
        self._pushed.update({name: (value, now) for name, value in parameters.items()})
        self._attributes.setdefault("parameters", {}).update(parameters)
        self._apply_sticky()
        return self.get("machMode") != mode

    def _apply_recent_push(self, started, previous):
        """Put recent pushed values back, except those changed from Home Assistant since."""
        self._pushed = {
            name: (value, received) for name, (value, received) in self._pushed.items()
            if received > started - PUSH_GRACE and str(previous.get(name, value)) == str(value)
        }
        if self._pushed:
            self._attributes.setdefault("parameters", {}).update(
                {name: value for name, (value, _) in self._pushed.items()}
            )

    async def load_context(self):
        started = time.monotonic()
        data = await self._hon.async_get_context(self)
        previous = self._attributes.get("parameters") or {}
        self._attributes = data or {}

        shadow = self._attributes.pop("shadow", None)
        if not shadow:
            _LOGGER.warning("Unable to get device context: no shadow data in: %s", self._attributes)
            self._apply_recent_push(started, previous)
            return

        parameters = shadow.get("parameters")
        if not parameters:
            _LOGGER.warning("Unable to get device context: no parameters in shadow data. %s", self._attributes)
            self._apply_recent_push(started, previous)
            return

        for name, values in parameters.items():
            self._attributes.setdefault("parameters", {})[name] = values.get("parNewVal")

        self._apply_recent_push(started, previous)
        self._apply_sticky()
            
    @property
    def data(self):
        return {"attributes": self.attributes, "appliance": self.appliance, "statistics": self.statistics, "maintenance": self._maintenance, **self.parameters}

    @property
    def appliance_type(self):
        return self._appliance.get("applianceTypeName")

    @property
    def mac_address(self):
        return self._appliance.get("macAddress")

    @property
    def model_name(self):
        return self._appliance.get("modelName")

    @property
    def name(self):
        return self._name

    @property
    def commands_options(self):
        return self._appliance_model.get("options")

    @property
    def commands(self):
        return self._commands
    
    @property
    def attributes(self):
        return self._attributes

    @property
    def statistics(self):
        return self._statistics

    @property
    def appliance(self):
        return self._appliance

    @property
    def settings(self):
        result = {}
        for name, command in self._commands.items():
            for key, setting in command.settings.items():
                result[f"{name}.{key}"] = setting
        return result

    @property
    def parameters(self):
        result = {}
        for name, command in self._commands.items():
            for key, parameter in command.parameters.items():
                result.setdefault(name, {})[key] = parameter.value
        return result
        
    """ 
    def update_command(self, command, parameters):
        for key in command.parameters.keys():
            if( key in parameters 
                and command.parameters.get(key).value != parameters.get(key) 
                and not isinstance(command.parameters.get(key), HonParameterFixed)):

                if( isinstance(command.parameters.get(key), HonParameterEnum) and parameters.get(key) not in command.parameters.get(key).values): 
                    _LOGGER.warning(f"Unable to update parameter [{key}] with value [{parameters.get(key)}] because not in range {command.parameters.get(key).values}. Use default instead.")
                else:
                    command.parameters.get(key).value = parameters.get(key) """

    def update_command(self, command, parameters):
        for key in command.parameters.keys():
            param = command.parameters.get(key)

            if (key not in parameters or isinstance(param, HonParameterFixed)):
                continue

            new_val = parameters.get(key)
            if param.value == new_val:
                continue

            try:
                param.value = new_val

            except Exception as e:
                _LOGGER.warning("Update_command: Invalid %s=%s (%s)", key, new_val, e)

                # 👉 fallback intelligent
                if hasattr(param, "default"):
                    try:
                        param.value = param.default
                        _LOGGER.warning("Update_command: Use Fallback %s -> default %s", key, param.default)
                    except Exception:
                        pass

    def settings_command(self, parameters = {}):
        if( "settings" not in self._commands ):
            raise ValueError("No command to update settings of the device")
        command = self._commands.get("settings")
        self.update_command(command, self.attributes.get("parameters", {}))
        self._remember_sticky(parameters)
        self.update_command(command, parameters)

        # Update for next command (in case no refresh happens yet)
        for key in command.parameters.keys():
            self.attributes.setdefault("parameters", {})[key] = command.parameters.get(key).value

        return command

    def start_command(self, program = None, parameters = {}):
        if( "startProgram" not in self._commands ):
            raise ValueError("No command to start the device")
        command = self._commands.get("startProgram")
        if program is not None:
            command.set_program(program)
        # Return the new default command
        command = self._commands.get("startProgram")
        self.update_command(command, self.attributes.get("parameters", {}))
        self._remember_sticky(parameters)
        self.update_command(command, parameters)
    
        # Update for next command (in case no refresh happens yet)
        for key in command.parameters.keys():
            self.attributes.setdefault("parameters", {})[key] = command.parameters.get(key).value

        return command

    def get_setting(self, setting_key):
        command_name, parameter_key = setting_key.split(".", 1)
        command = self._commands.get(command_name)
        if command is None:
            return None
        return command.settings.get(parameter_key)

    def has_current_setting(self, setting_key):
        command_name, parameter_key = setting_key.split(".", 1)
        command = self._commands.get(command_name)
        if command is None:
            return False
        return parameter_key in command.parameters

    def stop_command(self, parameters = {}):
        if( "stopProgram" in self._commands ):
            command = self._commands.get("stopProgram")
            self.update_command(command, self.attributes["parameters"])
            self.update_command(command, parameters)
            return command
        raise ValueError("No command to stop the device")

    async def load_commands(self):
        commands = await self._hon.load_commands(self._appliance)

        if not commands:
            # Some appliances (e.g. a Haier TV) legitimately return no command
            # set. That's a normal state, not an error worth alarming about.
            _LOGGER.debug(
                "No command set returned for %s (type %s); skipping command setup.",
                self._name, self._type_name,
            )
            return

        try:
            self._appliance_model = commands.pop("applianceModel")
        except KeyError:
            _LOGGER.error(f"Unable to load device commands. Please try to restart. Current value: [{commands}]")
            return

        for item in ["options", "dictionaryId"]:
            commands.pop(item)

        for command, attr in commands.items():
            if "parameters" in attr:
                self._commands[command] = HonCommand(command, attr, self._hon, self)
            if "setParameters" in attr and "parameters" in attr[list(attr)[0]]:
                self._commands[command] = HonCommand(command, attr.get("setParameters"), self._hon, self)
            elif "parameters" in attr[list(attr)[0]]:
                multi = {}
                for program_name, attr2 in attr.items():
                    program = program_name.split(".")[-1].lower()
                    cmd = HonCommand(command, attr2, self._hon, self, multi=multi, program=program, program_name=program_name)
                    multi[program] = cmd
                    self._commands[command] = cmd

    async def load_statistics(self):
        self._statistics = await self._hon.load_statistics(self)

    async def load_maintenance(self):
        self._maintenance = await self._hon.load_maintenance(self)

    async def refresh_slow_data(self):
        """Refresh the data that is not part of the context, only when it is due."""
        # The connection reloads the appliance list with every new session
        for appliance in self._hon.appliances:
            if appliance.get("macAddress") == self.mac_address:
                self._appliance = appliance

        if self._type_id in CYCLE_TYPES and self.has("machMode"):
            dish_washer = self._type_id == APPLIANCE_TYPE.DISH_WASHER
            active = self.get("machMode") in (DISH_WASHER_ACTIVE_MODES if dish_washer else CYCLE_ACTIVE_MODES)
            if self._cycle_active and not active:
                self._slow_data_due = min(self._slow_data_due, time.monotonic() + CYCLE_END_DELAY)
            self._cycle_active = active

        if time.monotonic() < self._slow_data_due:
            return
        try:
            statistics = await self._hon.load_statistics(self)
            maintenance = await self._hon.load_maintenance(self)
        except Exception as e:
            _LOGGER.debug("[%s] Unable to refresh statistics: %s", self._name, e)
            self._slow_data_due = time.monotonic() + SLOW_DATA_RETRY
            return
        self._statistics = statistics or self._statistics
        self._maintenance = maintenance or self._maintenance
        self._slow_data_due = time.monotonic() + SLOW_DATA_INTERVAL

    @property
    def device_info(self):
        return {
            "identifiers": {
                (DOMAIN, self._mac, self._type_name)
            },
            "name": self._name,
            "manufacturer": self._brand,
            "model": self._model,
            "sw_version": self._fw_version,
        }
