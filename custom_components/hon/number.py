import logging
import re
from .const import DOMAIN, APPLIANCE_DEFAULT_NAME
from .parameter import HonParameterRange
from .program import HonProgramEntity

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.const import UnitOfTime
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode

_LOGGER = logging.getLogger(__name__)

# Appliance settings shown as a number: key, name, icon
SETTINGS = (
    ("waterHard", "Water hardness", "mdi:water-opacity"),
    ("multiDosingLevelRA", "Rinse aid dose", "mdi:cup-water"),
)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    hon = hass.data[DOMAIN][entry.unique_id]
    appliances = []
    for appliance in hon.appliances:
        coordinator = await hon.async_get_coordinator(appliance)
        device = coordinator.device

        if device.has_programs and "startProgram.delayTime" in device.settings:
            appliances.append(HonProgramDelay(coordinator, "delayTime", "Start delay option", "mdi:timer-plus"))

        for key, name, icon in SETTINGS:
            if isinstance(device.settings.get(f"settings.{key}"), HonParameterRange):
                description = NumberEntityDescription(
                    key=f"settings.{key}",
                    name=name,
                    entity_category=EntityCategory.CONFIG,
                    icon=icon,
                )
                appliances.append(HonNumber(hon, coordinator, appliance, description))

    async_add_entities(appliances)


class HonProgramDelay(HonProgramEntity, NumberEntity):
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_mode = NumberMode.BOX

    @property
    def native_min_value(self) -> float:
        return self._parameter.min if self._parameter else 0

    @property
    def native_max_value(self) -> float:
        return self._parameter.max if self._parameter else 0

    @property
    def native_step(self) -> float:
        return self._parameter.step if self._parameter else 1

    @property
    def native_value(self) -> float | None:
        return self._parameter.value if self._parameter else None

    async def async_set_native_value(self, value: float) -> None:
        self._set_parameter(int(value))


class HonBaseNumberEntity(CoordinatorEntity, NumberEntity):
    def __init__(self, coordinator, appliance, key, sensor_name) -> None:
        super().__init__(coordinator)
        self._coordinator   = coordinator
        self._mac           = appliance["macAddress"]
        self._type_id       = appliance["applianceTypeId"]
        self._name          = appliance.get("nickName", APPLIANCE_DEFAULT_NAME.get(str(self._type_id), "Device ID: " + str(self._type_id)))
        self._brand         = appliance["brand"]
        self._model         = appliance["modelName"]
        self._fw_version    = appliance["fwVersion"]
        self._type_name     = appliance["applianceTypeName"]
        self._key           = key
        self._device        = coordinator.device


        #Generate unique ID from key
        key_formatted = re.sub(r'(?<!^)(?=[A-Z])', '_', key).lower()
        if( len(key_formatted) <= 0 ): 
            key_formatted = re.sub(r'(?<!^)(?=[A-Z])', '_', sensor_name).lower()
        self._attr_unique_id = self._mac + "_" + key_formatted
        
        self._attr_name = self._name + " " + sensor_name
        self.coordinator_update()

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

    @callback
    def _handle_coordinator_update(self):
        if self._coordinator.data is False:
            return
        self.coordinator_update()
        self.async_write_ha_state()

    def coordinator_update(self):
        self._attr_native_value = self._device.get(self._key)


class HonNumber(HonBaseNumberEntity):
    _attr_has_entity_name = False  
    _attr_mode = NumberMode.BOX

    def __init__(self, hon, coordinator, appliance, description) -> None:
        super().__init__(coordinator, appliance, description.key, description.name)

        self._coordinator = coordinator
        self._device = coordinator.device
        self.entity_description = description
        
        #param_display = description.key.replace("startProgram.", "").replace("tempSelZ", "Zone ")
        #self._attr_name = f"{self._name} {param_display}"
        #_LOGGER.error(self._attr_name)
        self._attr_unique_id = f"{self._mac}-number-{description.key}"
        self._refresh_bounds()

    def _get_setting(self):
        return self._device.get_setting(self.entity_description.key)

    def _refresh_bounds(self):
        setting = self._get_setting()
        if isinstance(setting, HonParameterRange):
            self._attr_native_max_value = setting.max
            self._attr_native_min_value = setting.min
            self._attr_native_step = setting.step

    @property
    def native_value(self) -> float | None:
        setting = self._get_setting()
        if setting is None:
            return None
        # The command holds its default until it is sent, the device has the real value
        return self._device.getFloat(setting.key) if self._device.has(setting.key) else setting.value

    async def async_set_native_value(self, value: float) -> None:
        command_name, parameter_name = self.entity_description.key.split(".", 1)
        if command_name == "settings":
            command = self._device.settings_command({parameter_name: value})
            if not await command.send():
                raise HomeAssistantError(f"hOn rejected the change of {self._attr_name}")
            await self.coordinator.async_request_refresh()
            return

        self._device.start_command(parameters={parameter_name: value})
        self.coordinator.async_set_updated_data({})

    @callback
    def _handle_coordinator_update(self):
        setting = self._get_setting()
        self._refresh_bounds()
        self._attr_native_value = None if setting is None else setting.value
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return super().available and self._device.has_current_setting(
            self.entity_description.key
        )
