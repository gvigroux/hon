import logging
import asyncio
import json
from datetime import datetime, timedelta, timezone
from dateutil.tz import gettz
from typing import Optional
from enum import IntEnum

from .const import DOMAIN, APPLIANCE_TYPE
from .base import HonBaseCoordinator, HonBaseBinarySensorEntity

from homeassistant.core import callback
from homeassistant.helpers import entity_platform
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity import EntityCategory

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorDeviceClass,
)

_LOGGER = logging.getLogger(__name__)

PROGRAM_OPTION_TYPES = (
    APPLIANCE_TYPE.WASHING_MACHINE,
    APPLIANCE_TYPE.WASH_DRYER,
    APPLIANCE_TYPE.TUMBLE_DRYER,
    APPLIANCE_TYPE.DISH_WASHER,
)

PROGRAM_OPTIONS = (
    ("prewash", "Prewash", "mdi:washing-machine"),
    ("hygiene", "Hygiene", "mdi:shield-check"),
    ("anticrease", "Anti-crease", "mdi:iron-outline"),
    ("goodNight", "Good night", "mdi:weather-night"),
    ("extraRinse1", "Extra rinse 1", "mdi:water-plus"),
    ("extraRinse2", "Extra rinse 2", "mdi:water-plus"),
    ("extraRinse3", "Extra rinse 3", "mdi:water-plus"),
    ("acquaplus", "Acquaplus", "mdi:waves"),
    ("intensive", "Intensive", "mdi:pot-steam"),
)

async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities) -> None:

    hon = hass.data[DOMAIN][entry.unique_id]

    appliances = []
    for appliance in hon.appliances:

        coordinator = await hon.async_get_coordinator(appliance)
        device = coordinator.device

        # Every device should have a OnOff status
        appliances.extend([HonBaseOnOff(hass, coordinator, entry, appliance)])

        if device.has("doorStatus"):
            if appliance["applianceTypeId"] == APPLIANCE_TYPE.DISH_WASHER:
                appliances.extend([HonBaseDishWasherDoorStatus(hass, coordinator, entry, appliance)])
            else:
                appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "doorStatus", "Door status", BinarySensorDeviceClass.DOOR)])
        if device.has("defrostStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "defrostStatus", "Defrost status", BinarySensorDeviceClass.RUNNING)])

        if device.has("saltStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "saltStatus", "Salt", BinarySensorDeviceClass.PRESENCE)])
        if device.has("rinseAidStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "rinseAidStatus", "Rinse aid", BinarySensorDeviceClass.PRESENCE)])
        

        if device.has("doorStatusZ1"):
            appliances.extend([HonBaseDoorStatus(hass, coordinator, entry, appliance, "Z1", "zone 1")])
        if device.has("doorStatusZ2"):
            appliances.extend([HonBaseDoorStatus(hass, coordinator, entry, appliance, "Z2", "zone 2")])
        if device.has("doorLockStatus"):
            appliances.extend([HonBaseDoorLockStatus(hass, coordinator, entry, appliance)])

        if device.has("door2StatusZ1"):
            appliances.extend([HonBaseDoor2Status(hass, coordinator, entry, appliance, "Z1", "zone 1")])
        if device.has("door2StatusZ2"):
            appliances.extend([HonBaseDoor2Status(hass, coordinator, entry, appliance, "Z2", "zone 2")])

        if device.has("lockStatus"):
            appliances.extend([HonBaseChildLockStatus(hass, coordinator, entry, appliance)])
        if device.has("lightStatus"):
            appliances.extend([HonBaseLightStatus(hass, coordinator, entry, appliance)])
        if device.has("remoteCtrValid"):
            appliances.extend([HonBaseRemoteControl(hass, coordinator, entry, appliance)])
        if device.has("preheatStatus"):
            appliances.extend([HonBasePreheating(hass, coordinator, entry, appliance)])
        if device.has("healthMode"):
            appliances.extend([HonBaseHealthMode(hass, coordinator, entry, appliance)])
        if device.has("muteStatus"):
            appliances.extend([HonBaseMuteStatus(hass, coordinator, entry, appliance)])

        # WH (Water Heater) additional binary sensors
        if device.has("heatingStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "heatingStatus", "Heating", BinarySensorDeviceClass.HEAT)])
        if device.has("anodeMaintenanceStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "anodeMaintenanceStatus", "Anode maintenance", BinarySensorDeviceClass.PROBLEM)])
        if device.has("tankMaintenanceStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "tankMaintenanceStatus", "Tank maintenance", BinarySensorDeviceClass.PROBLEM)])

        # WM additional binary sensors
        if device.has("pause"):
            appliances.extend([HonBasePauseStatus(hass, coordinator, entry, appliance)])
        if device.has("nightWashStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "nightWashStatus", "Night wash", BinarySensorDeviceClass.RUNNING)])
        if device.has("steamStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "steamStatus", "Steam", BinarySensorDeviceClass.RUNNING)])
        if device.has("energySavingStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "energySavingStatus", "Energy saving", BinarySensorDeviceClass.RUNNING)])

        # DW additional binary sensors
        if device.has("extraDry"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "extraDry", "Extra dry", BinarySensorDeviceClass.RUNNING)])
        if device.has("halfLoad"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "halfLoad", "Half load", BinarySensorDeviceClass.RUNNING)])
        if device.has("openDoor"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "openDoor", "Open door at end", BinarySensorDeviceClass.RUNNING)])
        if device.has("ecoExpress"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "ecoExpress", "Eco express", BinarySensorDeviceClass.RUNNING)])

        # Options of the selected program (washing machines, dryers and dishwashers)
        if appliance["applianceTypeId"] in PROGRAM_OPTION_TYPES:
            for key, name, icon in PROGRAM_OPTIONS:
                if device.has(key):
                    appliances.extend([HonBaseProgramOption(hass, coordinator, entry, appliance, key, name, icon)])

        # AC self-cleaning
        if device.has("selfCleaningStatus"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "selfCleaningStatus", "Self clean", BinarySensorDeviceClass.RUNNING)])
        if device.has("selfCleaning56Status"):
            appliances.extend([HonBaseGenericStatus(hass, coordinator, entry, appliance, "selfCleaning56Status", "Steri clean 56°C", BinarySensorDeviceClass.RUNNING)])

        # Cloud connection of the appliance
        if device.get("attributes.lastConnEvent.category") is not None:
            appliances.extend([HonBaseConnected(hass, coordinator, entry, appliance)])

        # Induction Hob (HAISJ64MC) settings
        for i in range(1, 5):
           if device.has(f"onOffStatusZ{i}"):
              appliances.extend([HonHobZoneOnOff(hass, coordinator, entry, appliance, f"onOffStatusZ{i}", f"Zone {i} State")])
           if device.has(f"panStatusZ{i}"):
              appliances.extend([HonHobZonePanPresence(hass, coordinator, entry, appliance, f"panStatusZ{i}", f"Zone {i} Pan")])
           if device.has(f"hotStatusZ{i}"):
              appliances.extend([HonHobZoneHotStatus(hass, coordinator, entry, appliance, f"hotStatusZ{i}", f"Zone {i} Hot")])


    async_add_entities(appliances)



class HonBaseGenericStatus(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name, device_class) -> None:
        super().__init__(coordinator, appliance, key, name)
        self._attr_device_class = device_class



class HonBaseProgramOption(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name, icon) -> None:
        super().__init__(coordinator, appliance, key, name)
        self._attr_icon = icon


class HonBaseConnected(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "connected", "Connected")

        self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
        self._attr_entity_category = EntityCategory.DIAGNOSTIC

    def coordinator_update(self):
        category = self._device.get("attributes.lastConnEvent.category")
        self._attr_is_on = None if category is None else category == "CONNECTED"


class HonBaseOnOff(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "onOffStatus", "Status")

        self._attr_device_class = BinarySensorDeviceClass.POWER

    def coordinator_update(self):
        if self._device.has("onOffStatus"):
            self._attr_is_on = self._device.get("onOffStatus") == "1"
        else:
            self._attr_is_on = self._device.get("attributes.lastConnEvent.category") == "CONNECTED"

class HonBaseDishWasherDoorStatus(HonBaseBinarySensorEntity):
    # With automatic door opening the dish washer opens the door at the end of the program and powers down a few
    # minutes later. The cloud keeps the last doorStatus ("1" = open) until the next power on, so the door looked
    # open long after it was closed. Report the door only while the appliance is connected.
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "doorStatus", "Door status")
        self._attr_device_class = BinarySensorDeviceClass.DOOR

    @property
    def available(self):
        return super().available and self._device.get("attributes.lastConnEvent.category") != "DISCONNECTED"

    def coordinator_update(self):
        self._attr_is_on = self._device.get("doorStatus") == "1"

class HonBaseDoorStatus(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, zone, zone_name) -> None:
        super().__init__(coordinator, appliance, "doorStatus" + zone, f"Door status {zone_name}")

        self._attr_device_class = BinarySensorDeviceClass.DOOR

class HonBaseDoor2Status(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, zone, zone_name) -> None:
        super().__init__(coordinator, appliance, "door2Status" + zone, f"Door 2 status {zone_name}")

        self._attr_device_class = BinarySensorDeviceClass.DOOR


class HonBaseLightStatus(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "lightStatus", "Light")

        self._attr_device_class = BinarySensorDeviceClass.LIGHT
        self._attr_icon = "mdi:lightbulb"

        self._attr_supported_attributes = ["SET_LIGHT"]

    @property
    def supported_attributes(self) -> set[str] | None:
        return self._attr_supported_attributes

class HonBaseRemoteControl(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "remoteCtrValid", "Remote control")

        self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
        self._attr_icon = "mdi:remote"


class HonBaseDoorLockStatus(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "doorLockStatus", "Door lock")

        self._attr_device_class = BinarySensorDeviceClass.LOCK

    def coordinator_update(self):
        self._attr_is_on = self._device.get("doorLockStatus") == "0"


class HonBaseChildLockStatus(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "lockStatus", "Child lock")

        translation_key = "lockStatus"
        self._attr_device_class = BinarySensorDeviceClass.LOCK

    def coordinator_update(self):
        self._attr_is_on = self._device.get("lockStatus") == "0"

class HonBasePreheating(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "preheatStatus", "Preheating")

        self._attr_device_class = BinarySensorDeviceClass.HEAT
        self._attr_icon = "mdi:thermometer-chevron-up"


class HonBaseHealthMode(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "healthMode", "Health mode")

        self._attr_device_class = BinarySensorDeviceClass.RUNNING
        self._attr_icon = "mdi:doctor"


class HonBaseMuteStatus(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "muteStatus", "Mute")

        self._attr_icon = "mdi:volume-off"

    def coordinator_update(self):
        self._attr_is_on = self._device.get("muteStatus") == "1"


class HonBasePauseStatus(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "pause", "Paused")

        self._attr_icon = "mdi:pause-circle"

    def coordinator_update(self):
        self._attr_is_on = self._device.get("pause") == "1"


class HonHobZoneOnOff(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name) -> None:
        super().__init__(coordinator, appliance, key, name)

        self._attr_device_class = BinarySensorDeviceClass.POWER

    def coordinator_update(self):
        self._attr_is_on = self._device.get(self._key) == "1" 


class HonHobZonePanPresence(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name) -> None:
        super().__init__(coordinator, appliance, key, name)
            
        self._attr_device_class = BinarySensorDeviceClass.PRESENCE
        self._attr_icon = "mdi:pot-steam"

    def coordinator_update(self):
        self._attr_is_on = self._device.get(self._key) == "1" 


class HonHobZoneHotStatus(HonBaseBinarySensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name) -> None:
        super().__init__(coordinator, appliance, key, name)
        
        self._attr_device_class = BinarySensorDeviceClass.HEAT
        self._attr_icon = "mdi:thermometer-chevron-up"

    def coordinator_update(self):
        self._attr_is_on = self._device.get(self._key) == "1" 
