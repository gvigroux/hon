import logging
from .const import DOMAIN
from .program import HonProgramEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import HomeAssistantError

from homeassistant.helpers import entity_registry as er
from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.components.persistent_notification import create
#from homeassistant.helpers.template import device_id as get_device_id

_LOGGER = logging.getLogger(__name__)

# Command, key, name, icon and the machMode values where it makes sense
PROGRAM_COMMANDS = (
    ("pauseProgram", "pause_program", "Pause program", "mdi:pause", ("2",)),
    ("resumeProgram", "resume_program", "Resume program", "mdi:play-pause", ("3",)),
    ("stopProgram", "stop_program", "Stop program", "mdi:stop", ("2", "3", "4", "5")),
)

# The drum counter is not here: the appliance resets it with its cleaning program
MAINTENANCE_RESETS = (
    ("filterCleaning", "Confirm filter cleaning", "mdi:air-filter", ("WM", "WD", "DW")),
    ("drawerCleaning", "Confirm drawer cleaning", "mdi:tray", ("WM", "WD", "DW")),
    ("sprayArmsCleaning", "Confirm spray arms cleaning", "mdi:sprinkler", ("DW",)),
)

async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities) -> None:

    hon = hass.data[DOMAIN][entry.unique_id]

    appliances = []
    for appliance in hon.appliances:

        coordinator = await hon.async_get_coordinator(appliance)
        device = coordinator.device
        appliances.extend([HonBaseButtonEntity(coordinator, appliance)])
        if( "settings" in device.commands ):
            appliances.extend([HonBaseSettingsButtonEntity(coordinator, appliance)])
        if device.has_programs:
            appliances.append(HonStartButton(coordinator, "start_program", "Start selected program", "mdi:play"))
            for command, key, name, icon, modes in PROGRAM_COMMANDS:
                if command in device.commands:
                    appliances.append(HonProgramCommandButton(coordinator, key, name, icon, command, modes))
        for key, name, icon, types in MAINTENANCE_RESETS:
            if device.appliance_type in types and device.has(f"maintenance.{key}.remaining"):
                appliances.append(HonMaintenanceResetButton(coordinator, key, name, icon))
    async_add_entities(appliances)


class HonStartButton(HonProgramEntity, ButtonEntity):
    _attr_entity_category = None

    @property
    def available(self) -> bool:
        return (
            CoordinatorEntity.available.fget(self)
            and self._device.selected_program is not None
            and self._device.get("remoteCtrValid") == "1"
            and self._device.get("machMode") not in ("2", "3")
        )

    async def async_press(self) -> None:
        if not await self._device.start_selected_program():
            raise HomeAssistantError("hOn rejected the start of the program")
        await self.coordinator.async_request_refresh()


class HonProgramCommandButton(HonProgramEntity, ButtonEntity):
    _attr_entity_category = None

    def __init__(self, coordinator, key, name, icon, command, modes) -> None:
        super().__init__(coordinator, key, name, icon)
        self._command = command
        self._modes = modes

    @property
    def available(self) -> bool:
        return CoordinatorEntity.available.fget(self) and self._device.get("machMode") in self._modes

    async def async_press(self) -> None:
        if not await self._device.commands[self._command].send():
            raise HomeAssistantError(f"hOn rejected the {self._command} command")
        await self.coordinator.async_request_refresh()


class HonMaintenanceResetButton(HonProgramEntity, ButtonEntity):
    """Confirm a cleaning, as the button of the hOn app does."""

    @property
    def available(self) -> bool:
        return CoordinatorEntity.available.fget(self)

    async def async_press(self) -> None:
        if not await self._device.reset_maintenance(self._key):
            raise HomeAssistantError("hOn rejected the reset of the counter")
        await self.coordinator.async_request_refresh()


class HonBaseButtonEntity(CoordinatorEntity, ButtonEntity):
    def __init__(self, coordinator, appliance) -> None:
        super().__init__(coordinator)
        self._coordinator   = coordinator
        self._device        = coordinator.device

        self._attr_unique_id = self._device.mac_address + "_start_button"
        self._attr_name = self._device.name + " Get programs details"

    @property
    def device_info(self):
        return self._device.device_info

    async def async_press(self) -> None:
        """Handle the button press."""
        command = self._device.commands.get("startProgram")
        programs = command.get_programs()
        #device_id = get_device_id(self._coordinator.hass, self.entity_id)
        device_id = None
        entry = er.async_get(self._coordinator.hass).async_get(self.entity_id)
        if entry:
            device_id = entry.device_id

        for program in programs.keys():
            command.set_program(program)
            command = self._device.commands.get("startProgram")
            alert_text, example = command.dump()

            text = f"""#### Parameters:
{alert_text}
#### Start this program with default parameters:
    service: hon.start_program
    data:
      program: {program}
    target:
      device_id: {device_id}

#### Start this program with customized parameters:
    service: hon.start_program
    data:
      program: {program}
      parameters: >-
        {example}
    target:
      device_id: {device_id}
"""
            create(self._coordinator.hass, text, "Program ["+program+"]")



class HonBaseSettingsButtonEntity(CoordinatorEntity, ButtonEntity):
    def __init__(self, coordinator, appliance) -> None:
        super().__init__(coordinator)
        self._coordinator   = coordinator
        self._device        = coordinator.device

        self._attr_unique_id = self._device.mac_address + "_settings_button"
        self._attr_name = self._device.name + " Get settings details"

    @property
    def device_info(self):
        return self._device.device_info

    async def async_press(self) -> None:
        """Handle the button press."""
        #device_id = get_device_id(self._coordinator.hass, self.entity_id)
        device_id = None
        entry = er.async_get(self._coordinator.hass).async_get(self.entity_id)
        if entry:
            device_id = entry.device_id
        command = self._device.commands.get("settings")
        alert_text, example = command.dump()

        text = f"""#### Parameters:
{alert_text}
#### Update settings:
    service: hon.update_settings
    data:
      parameters: >-
        {example}
    target:
      device_id: {device_id}
"""
        create(self._coordinator.hass, text, "Get all settings")

