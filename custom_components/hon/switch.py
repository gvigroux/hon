import logging
from dataclasses import dataclass
from typing import Any


from .const import DOMAIN
from .device import HonDevice, STICKY_PARAMETERS
from .parameter import HonParameter, HonParameterFixed, HonParameterEnum, HonParameterRange, HonParameterProgram
from .base import HonBaseCoordinator, HonBaseSwitchEntity
from .binary_sensor import PROGRAM_OPTIONS
from .program import HonProgramEntity


from homeassistant.core import callback
from homeassistant.const import STATE_ON, STATE_OFF
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.components.switch import SwitchEntityDescription, SwitchEntity

_LOGGER = logging.getLogger(__name__)

DISHWASHER_OPTIONS = (
    ("ecoExpress", "Eco express", "mdi:sprout"),
    ("halfLoad", "Half load", "mdi:circle-half-full"),
    ("extraDry", "Extra dry", "mdi:weather-sunny"),
    ("openDoor", "Open door at end", "mdi:door-open"),
)

@dataclass(frozen=True)
class HonControlSwitchEntityDescription(SwitchEntityDescription):
    turn_on_key: str = ""
    turn_off_key: str = ""


@dataclass(frozen=True)
class HonSwitchEntityDescription(SwitchEntityDescription):
    pass



async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities) -> None:

    hon = hass.data[DOMAIN][entry.unique_id]

    appliances = []
    for appliance in hon.appliances:
        coordinator = await hon.async_get_coordinator(appliance)
        device = coordinator.device

        if device.has_programs:
            for key, name, icon in PROGRAM_OPTIONS + DISHWASHER_OPTIONS:
                if f"startProgram.{key}" in device.settings:
                    appliances.append(HonProgramOptionSwitch(coordinator, key, f"{name} option", icon))

        if isinstance(device.settings.get("settings.buzzerDisabled"), HonParameterRange):
            appliances.append(HonBuzzerSwitch(coordinator, appliance, HonSwitchEntityDescription(
                key="buzzerDisabled",
                name="Buzzer",
                icon="mdi:volume-high",
                entity_category=EntityCategory.CONFIG,
            )))

        if (("settings" in device.commands) 
            and (device.get("silentSleepStatus", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="silentSleepStatus",
                name="Sleep Mode",
                icon="mdi:bed",
                translation_key="sleep_mode",
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description)])
            await coordinator.async_request_refresh()

        if (("settings" in device.commands) 
            and (device.get("screenDisplayStatus", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="screenDisplayStatus",
                name="Screen Display",
                icon="mdi:monitor-small",
                translation_key="screen_display_status",
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description)])
            await coordinator.async_request_refresh()


        if (("settings" in device.commands) 
            and (device.get("muteStatus", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="muteStatus",
                name="Silent Mode",
                icon="mdi:volume-off",
                translation_key="silent_mode",
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description)])
            await coordinator.async_request_refresh()


        if (("settings" in device.commands) 
            and (device.get("echoStatus", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="echoStatus",
                name="Echo",
                icon="mdi:account-voice",
                translation_key="echo_status"
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description, True)])
            await coordinator.async_request_refresh()


        if (("settings" in device.commands) 
            and (device.get("rapidMode", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="rapidMode",
                name="Rapid Mode",
                icon="mdi:car-turbocharger",
                translation_key="rapid_mode",
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description)])
            await coordinator.async_request_refresh()


        if (("settings" in device.commands) 
            and (device.get("10degreeHeatingStatus", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="10degreeHeatingStatus",
                name="10° Heating",
                icon="mdi:heat-wave",
                translation_key="10_degree_heating",
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description)])
            await coordinator.async_request_refresh()


        if (("settings" in device.commands) 
            and (device.get("ecoMode", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="ecoMode",
                name="Eco Mode",
                icon="mdi:sprout",
                translation_key="eco_mode",
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description)])
            await coordinator.async_request_refresh()

        if (("settings" in device.commands) 
            and (device.get("ecoMode", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="turboMode",
                name="Turbo Mode",
                icon="mdi:rocket-launch",
                translation_key="turbo_mode",
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description)])
            await coordinator.async_request_refresh()

        if (("settings" in device.commands) 
            and (device.get("healthMode", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="healthMode",
                name="Health Mode",
                icon="mdi:heart",
                translation_key="health_mode",
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description)])
            await coordinator.async_request_refresh()

        if (("settings" in device.commands)
            and (device.get("lightStatus", "N/A") != "N/A")):

            description = HonSwitchEntityDescription(
                key="lightStatus",
                name="Light",
                icon="mdi:lightbulb",
                translation_key="light_status",
            )
            appliances.extend([HonSwitchEntity(hass, coordinator, entry, appliance, description)])
            await coordinator.async_request_refresh()


    async_add_entities(appliances)




class HonProgramOptionSwitch(HonProgramEntity, SwitchEntity):
    """Option of the selected program, sent by the start button."""

    @property
    def available(self) -> bool:
        return super().available and isinstance(self._parameter, HonParameterRange)

    @property
    def is_on(self) -> bool | None:
        return str(self._parameter.value) == "1" if self._parameter else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._set_parameter(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._set_parameter(0)


class HonBuzzerSwitch(HonBaseSwitchEntity):
    @property
    def is_on(self) -> bool | None:
        return self._device.get(self._key) == "0" if self._device.has(self._key) else None

    async def _async_send(self, value) -> None:
        if not await self._device.settings_command({self._key: value}).send():
            raise HomeAssistantError("hOn rejected the change of the buzzer")
        self._device.set(self._key, value)
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_send("0")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_send("1")


class HonSwitchEntity(HonBaseSwitchEntity, RestoreEntity):
    entity_description: HonSwitchEntityDescription

    def __init__(self, hass, coordinator, entry, appliance, entity_description, invert = False) -> None:
        super().__init__(coordinator, appliance, entity_description)
        self.invert = invert

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # The cloud reports an unreliable value for some parameters (e.g. echoStatus,
        # issue #268). Restore the last state chosen in Home Assistant so it survives
        # a restart and is sent with the next command, instead of the cloud value.
        if self.entity_description.key not in STICKY_PARAMETERS:
            return
        last_state = await self.async_get_last_state()
        if last_state is None or last_state.state not in (STATE_ON, STATE_OFF):
            return
        self._device.set_sticky(self.entity_description.key,
                                self._target_value(last_state.state == STATE_ON))
        self._attr_is_on = self.is_on
        self.async_write_ha_state()

    def _setting_key(self) -> str:
        return f"settings.{self.entity_description.key}"

    def _setting(self):
        return self._device.settings.get(self._setting_key())

    def _target_value(self, turn_on: bool) -> str:
        value = "1" if turn_on else "0"
        if self.invert:
            value = "0" if turn_on else "1"
        return value

    @property
    def is_on(self) -> bool | None:
        """Return True if entity is on."""
        if( self.invert == True ):
            return self._device.get(self.entity_description.key, "1") == "0"
        return self._device.get(self.entity_description.key, "0") == "1"

    async def async_turn_on(self, **kwargs: Any) -> None:
        if self.entity_description.key == "lightStatus":
            value = self._target_value(True)
            await self.coordinator.async_set({"lightStatus": value})
            self._device.set("lightStatus", value)
            self.async_write_ha_state()
            self.coordinator.async_set_updated_data({})
            return

        setting = self._setting()
        if setting is not None:
            if type(setting) == HonParameter:
                return
            if self.invert:
                setting.value = setting.min if isinstance(setting, HonParameterRange) else 0
            else:
                setting.value = setting.max if isinstance(setting, HonParameterRange) else 1
            await self._device.commands["settings"].send()
            value = str(setting.value)
        else:
            value = self._target_value(True)
            await self.coordinator.async_set({self.entity_description.key: value})

        self._device.set(self.entity_description.key, value)
        self.async_write_ha_state()
        self.coordinator.async_set_updated_data({})

    async def async_turn_off(self, **kwargs: Any) -> None:
        if self.entity_description.key == "lightStatus":
            value = self._target_value(False)
            await self.coordinator.async_set({"lightStatus": value})
            self._device.set("lightStatus", value)
            self.async_write_ha_state()
            self.coordinator.async_set_updated_data({})
            return

        setting = self._setting()
        if setting is not None:
            if type(setting) == HonParameter:
                return
            if self.invert:
                setting.value = setting.max if isinstance(setting, HonParameterRange) else 1
            else:
                setting.value = setting.min if isinstance(setting, HonParameterRange) else 0
            await self._device.commands["settings"].send()
            value = str(setting.value)
        else:
            value = self._target_value(False)
            await self.coordinator.async_set({self.entity_description.key: value})

        self._device.set(self.entity_description.key, value)
        self.async_write_ha_state()
        self.coordinator.async_set_updated_data({})

    @property
    def available(self) -> bool:
        """Return True if entity is available."""
        if not super().available:
            _LOGGER.warning("HonSwitchEntity not available: super() is not")
            return False
        if not self._device.get("remoteCtrValid", "1") == "1":
            _LOGGER.warning("HonSwitchEntity not available: remoteCtrValid==1")
            return False
        if self._device.get("attributes.lastConnEvent.category") == "DISCONNECTED":
            _LOGGER.warning("HonSwitchEntity not available: DISCONNECTED")
            return False
        
        setting = self._setting()

        if setting is None:
            return self._device.get(self.entity_description.key, None) is not None

        #_LOGGER.warning(setting)
        #if isinstance(setting, HonParameterRange) and len(setting.values) < 2:
        #    return False
        return True

    @callback
    def _handle_coordinator_update(self, update: bool = True) -> None:
        #if( self._key == "screenDisplayStatus" ):
        #    _LOGGER.warning(f"HonSwitchEntity screenDisplayStatus value {self._device.get(self._key)}" )
        #if( self._key == "echoStatus" ):
        #    _LOGGER.warning(f"HonSwitchEntity echoStatus value {self._device.get(self._key)}" )
        self._attr_is_on = self.is_on
        if update:
            self.async_write_ha_state()
