"""Base of the entities that prepare and control a program."""
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity


class HonProgramEntity(CoordinatorEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, key, name, icon) -> None:
        super().__init__(coordinator)
        self._device = coordinator.device
        self._key = key
        self._attr_name = f"{self._device.name} {name}"
        self._attr_icon = icon
        self._attr_unique_id = f"{self._device.mac_address}_control_{key}"

    @property
    def device_info(self):
        return self._device.device_info

    @property
    def _parameter(self):
        return self._device.program_parameter(self._key)

    @property
    def available(self) -> bool:
        return super().available and self._parameter is not None

    def _set_parameter(self, value) -> None:
        self._parameter.value = value
        self.coordinator.async_update_listeners()
