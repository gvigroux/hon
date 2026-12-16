import logging
from datetime import datetime, timedelta, timezone

from homeassistant.core import callback
from homeassistant.components.sensor import (
    SensorEntity,
    SensorDeviceClass,
    SensorStateClass,
    SensorEntityDescription,
)

from homeassistant.const import (
    UnitOfTime,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfMass,
    UnitOfVolume,
    UnitOfDensity,
    UnitOfRatio,
    REVOLUTIONS_PER_MINUTE,
    PERCENTAGE,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity import EntityCategory
from homeassistant.util import dt as dt_util

from .const import DOMAIN, APPLIANCE_TYPE
from .base import HonBaseCoordinator, HonBaseSensorEntity

divider = 1.0

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass, entry: ConfigEntry, async_add_entities) -> None:

    hon = hass.data[DOMAIN][entry.unique_id]

    appliances = []
    for appliance in hon.appliances:

        coordinator = await hon.async_get_coordinator(appliance)
        device = coordinator.device

        # DEBUG: Tüm verileri logla
        _LOGGER.debug(f"=== Checking device: {device.name} ===")
        _LOGGER.debug(f"Device type: {device._type_name}")
        _LOGGER.debug(f"All attributes keys: {list(device.attributes.keys())}")
        
        if 'commandHistory' in device.attributes:
            _LOGGER.debug(f"Command History content: {device.attributes['commandHistory']}")
        
        # Program name sensörünü her cihaz için ekle (debug için)
        programName = device.getProgramName()
        _LOGGER.debug(f"getProgramName() result: {programName}")
        
        # Program name sensörünü ekle (değer None olsa bile)
        appliances.extend([HonBaseProgramName(hass, coordinator, entry, appliance)])
        _LOGGER.debug(f"Program name sensor added for {device.name}")

        if device.has("machMode"):
            appliances.extend([HonBaseMode(hass, coordinator, entry, appliance)])
        
        if device.has("temp"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "temp",        "Temperature")])
        if device.has("tempEnv"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempEnv",     "Environment temperature")])
        if device.has("tempIndoor"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempIndoor",  "Indoor temperature")])
        if device.has("tempOutdoor"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempOutdoor", "Outdoor temperature")])
        if device.has("tempSel"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempSel",     "Selected temperature")])
        if device.has("tempSelZ1"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempSelZ1",   "Selected temperature zone 1")])
        if device.has("tempSelZ2"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempSelZ2",   "Selected temperature zone 2")])
        if device.has("tempSelZ3"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempSelZ3",   "Selected temperature zone 3")])
        if device.has("tempSelZ4"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempSelZ4",   "Selected temperature zone 4")])
        if device.has("tempZ1"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempZ1",      "Temperature zone 1")])
        if device.has("tempZ2"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempZ2",      "Temperature zone 2")])
        if device.has("tempZ3"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempZ3",      "Temperature zone 3")])
        if device.has("tempZ4"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempZ4",      "Temperature zone 4")])

        # AW Domestic hot water sensors
        if device.has("tempDhw"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempDhw",      "Temperature domestic hot water")])
        if device.has("tempSelDhw"):
            appliances.extend([HonBaseTemperature(hass, coordinator, entry, appliance, "tempSelDhw",   "Selected temperature domestic hot water")])

        if device.has("remainingTimeMM"):
            appliances.extend([HonBaseStart(hass, coordinator, entry, appliance)])
            appliances.extend([HonBaseEnd(hass, coordinator, entry, appliance)])
            appliances.extend([HonBaseRemainingTime(hass, coordinator, entry, appliance)])

        if device.has("humidity") and device.getInt("humidity") > 0:
            appliances.extend([HonBaseHumidity(hass, coordinator, entry, appliance, "", "")])
        if device.has("humidityZ1") and device.getInt("humidityZ1") > 0:
            appliances.extend([HonBaseHumidity(hass, coordinator, entry, appliance, "Z1", "zone 1")])
        if device.has("humidityZ2") and device.getInt("humidityZ2") > 0:
            appliances.extend([HonBaseHumidity(hass, coordinator, entry, appliance, "Z2", "zone 2")])
        if device.has("humidityIndoor") and device.getFloat("humidityIndoor") > 0.0:
            appliances.extend([HonBaseHumidity(hass, coordinator, entry, appliance, "Indoor", "indoor")])
        if device.has("humidityOutdoor") and device.getFloat("humidityOutdoor") > 0.0:
            appliances.extend([HonBaseHumidity(hass, coordinator, entry, appliance, "Outdoor", "outdoor")])
        if device.has("humidityEnv") and device.getInt("humidityEnv") > 0:
            appliances.extend([HonBaseHumidity(hass, coordinator, entry, appliance, "Env", "environment")])

        if device.has("pm2p5ValueIndoor") and device.getFloat("pm2p5ValueIndoor") > 0:
            appliances.extend([HonBaseIndoorPM2p5(hass, coordinator, entry, appliance)])
        if device.has("pm10ValueIndoor") and device.getFloat("pm10ValueIndoor") > 0:
            appliances.extend([HonBaseIndoorPM10(hass, coordinator, entry, appliance)])

        if device.has("vocValueIndoor") and device.getFloat("vocValueIndoor") > 0:
            appliances.extend([HonBaseIndoorVOC(hass, coordinator, entry, appliance)])

        if device.has("coLevel"):
            appliances.extend([HonBaseCOlevel(hass, coordinator, entry, appliance)])
        if device.has("airQuality") and device.getFloat("airQuality") > 0:
            appliances.extend([HonBaseAIRquality(hass, coordinator, entry, appliance)])
        if device.has("mainFilterStatus"):
            appliances.extend([HonBaseMainFilter(hass, coordinator, entry, appliance)])
        if device.has("preFilterStatus"):
            appliances.extend([HonBasePreFilter(hass, coordinator, entry, appliance)])

        if device.has("dryLevel"):
            appliances.extend([HonBaseDryLevel(hass, coordinator, entry, appliance)])
        if device.has("prCode"):
            appliances.extend([HonBaseProgram(hass, coordinator, entry, appliance)])
        if device.has("prPhase"):
            appliances.extend([HonBaseProgramPhase(hass, coordinator, entry, appliance)])
        if device.has("prTime"):
            appliances.extend([HonBaseProgramDuration(hass, coordinator, entry, appliance)])

        if device.has("totalWaterUsed") and device.has("totalWashCycle"):
            appliances.extend([HonBaseMeanWaterConsumption(hass, coordinator, entry, appliance)])
        if device.has("totalElectricityUsed") and device.getFloat("totalElectricityUsed") > 0:
            appliances.extend([HonBaseTotalElectricityUsed(hass, coordinator, entry, appliance)])
        if device.has("totalWashCycle"):
            appliances.extend([HonBaseTotalWashCycle(hass, coordinator, entry, appliance)])
        if device.has("totalWaterUsed"):
            appliances.extend([HonBaseTotalWaterUsed(hass, coordinator, entry, appliance)])
        if device.has("actualWeight"):
            appliances.extend([HonBaseWeight(hass, coordinator, entry, appliance)])


        if device.has("currentWaterUsed"):
            appliances.extend([HonBaseCurrentWaterUsed(hass, coordinator, entry, appliance)])
        if device.has("errors"):
            appliances.extend([HonBaseError(hass, coordinator, entry, appliance)])
        elif device.has("error"):
            appliances.extend([HonBaseError(hass, coordinator, entry, appliance, "error")])
        if device.has("currentElectricityUsed"):
            appliances.extend([HonBaseCurrentElectricityUsed(hass, coordinator, entry, appliance)])
        if device.has("spinSpeed"):
            appliances.extend([HonBaseSpinSpeed(hass, coordinator, entry, appliance)])


        # Parameters found for some fridges
        if device.has("quickModeZ1"):
            appliances.extend([HonBaseInt(hass, coordinator, entry, appliance, "quickModeZ1", "Quick mode Zone 1", )])
        if device.has("quickModeZ2"):
            appliances.extend([HonBaseInt(hass, coordinator, entry, appliance, "quickModeZ2", "Quick mode Zone 2", )])
        if device.has("intelligenceMode"):
            appliances.extend([HonBaseInt(hass, coordinator, entry, appliance, "intelligenceMode", "Intelligence mode", )])
        if device.has("holidayMode"):
            appliances.extend([HonBaseInt(hass, coordinator, entry, appliance, "holidayMode", "Holiday mode", )])
        if device.has("sterilizationStatus"):
            appliances.extend([HonBaseInt(hass, coordinator, entry, appliance, "sterilizationStatus", "Sterilization status", )])

        # WH (Water Heater) additional sensors
        if device.has("power"):
            appliances.extend([HonBasePower(hass, coordinator, entry, appliance)])
        if device.has("remainingVolumeHotWater"):
            appliances.extend([HonBaseInt(hass, coordinator, entry, appliance, "remainingVolumeHotWater", "Remaining hot water")])
        if device.has("totalWorkTime"):
            appliances.extend([HonBaseWorkTime(hass, coordinator, entry, appliance)])

        # HW (heat pump water heater) additional sensors
        if device.has("remainingWaterLevel"):
            appliances.extend([HonBaseWaterLevel(hass, coordinator, entry, appliance)])
        for key, name, monthly in (
            ("energyConsumptionYearCp", "Compressor energy this year", False),
            ("energyConsumptionMonthCp", "Compressor energy this month", True),
            ("energyConsumptionYearEc", "Electric heater energy this year", False),
            ("energyConsumptionMonthEc", "Electric heater energy this month", True),
            ("accumulatedHeatYear", "Heat produced this year", False),
            ("accumulatedHeatMonth", "Heat produced this month", True),
        ):
            if device.has(key):
                appliances.extend([HonBaseEnergyList(hass, coordinator, entry, appliance, key, name, monthly)])

        # WM additional sensors
        if device.has("currentWashCycle"):
            appliances.extend([HonBaseCurrentWashCycle(hass, coordinator, entry, appliance)])
        if device.has("remainingRinseIterations"):
            appliances.extend([HonBaseInt(hass, coordinator, entry, appliance, "remainingRinseIterations", "Remaining rinse iterations")])
        if device.has("detergentPercent"):
            appliances.extend([HonBaseDetergentPercent(hass, coordinator, entry, appliance)])
        if device.has("haier_DetergentWeight"):
            appliances.extend([HonBaseDetergentWeight(hass, coordinator, entry, appliance, "haier_DetergentWeight", "Detergent weight")])
        if device.has("haier_SoftenerWeight"):
            appliances.extend([HonBaseDetergentWeight(hass, coordinator, entry, appliance, "haier_SoftenerWeight", "Softener weight")])
        if device.has("weight") and not device.has("actualWeight"):
            appliances.extend([HonBaseWeight(hass, coordinator, entry, appliance)])
        if device.has("dirtyLevel"):
            appliances.extend([HonBaseRawLevel(hass, coordinator, entry, appliance, "dirtyLevel", "Soil level", "mdi:liquid-spot")])
        if device.has("steamLevel"):
            appliances.extend([HonBaseRawLevel(hass, coordinator, entry, appliance, "steamLevel", "Steam level", "mdi:weather-fog")])
        for key, name in (
            ("temp0to30", "Washes up to 30°C"),
            ("temp40", "Washes at 40°C"),
            ("temp60to90", "Washes at 60-90°C"),
            ("temp45to55", "Washes at 45-55°C"),
            ("temp60to65", "Washes at 60-65°C"),
            ("temp70to75", "Washes at 70-75°C"),
        ):
            if device.has(key):
                appliances.extend([HonBaseTemperatureCounter(hass, coordinator, entry, appliance, key, name)])

        if any(device.has(key) for key in HonBaseTotalCycles.BANDS):
            appliances.extend([HonBaseTotalCycles(hass, coordinator, entry, appliance)])
        for position, programs in device.program_positions().items():
            if device.has(f"program{position}"):
                appliances.extend([HonBaseProgramCycles(hass, coordinator, entry, appliance, position, programs)])

        # DW additional sensors
        if device.has("detectedLoadLevel"):
            appliances.extend([HonBaseRawLevel(hass, coordinator, entry, appliance, "detectedLoadLevel", "Detected load level", "mdi:dishwasher")])
        if device.has("currentCycleTime"):
            appliances.extend([HonBaseCurrentCycleTime(hass, coordinator, entry, appliance)])
        if device.has("waterHard"):
            appliances.extend([HonBaseWaterHardness(hass, coordinator, entry, appliance)])
        if device.has("delayTime"):
            appliances.extend([HonBaseDelayTime(hass, coordinator, entry, appliance)])

        # TV sensors
        if device.has("volume"):
            appliances.extend([HonBaseVolume(hass, coordinator, entry, appliance)])
        if device.has("displayedApp"):
            appliances.extend([HonBaseDisplayedApp(hass, coordinator, entry, appliance)])

        # Statistics sensors
        if device.get("statistics.programsCounter") is not None:
            appliances.extend([HonBaseProgramsCounter(hass, coordinator, entry, appliance)])
            if device.get("statistics.mostUsedPrograms") is not None:
                appliances.extend([HonBaseMostUsedProgram(hass, coordinator, entry, appliance)])

        # Maintenance counters
        for key, name, icon in (
            ("filterCleaning", "Filter cleaning due in", "mdi:air-filter"),
            ("drumCleaning", "Drum cleaning due in", "mdi:washing-machine-alert"),
            ("drawerCleaning", "Drawer cleaning due in", "mdi:tray-alert"),
            ("sprayArmsCleaning", "Spray arms cleaning due in", "mdi:sprinkler"),
        ):
            if device.has(f"maintenance.{key}.remaining"):
                appliances.extend([HonBaseMaintenance(hass, coordinator, entry, appliance, key, name, icon)])

        # Dates kept by the cloud
        for key, name, icon, enabled in (
            ("lastSelfClean", "Last self clean", "mdi:calendar-check", True),
            ("lastCheckUp", "Last check-up", "mdi:calendar-search", True),
            ("attributes.lastConnEvent.instantTime", "Last connection change", "mdi:cloud-clock", False),
        ):
            if device.has(key):
                appliances.extend([HonBaseTimestamp(hass, coordinator, entry, appliance, key, name, icon, enabled)])

        # Hood: current suction (fan) speed, 0 = off .. 5 = max
        if device.appliance_type == "HO" and device.has("windSpeed"):
            appliances.extend([HonBaseInt(hass, coordinator, entry, appliance, "windSpeed", "Wind speed")])

       # Induction Hob (HAISJ64MC) settings
        for i in range(1, 5):
            if device.has(f"powerZ{i}"):
                appliances.extend([HonHobZoneLevel(hass, coordinator, entry, appliance, f"powerZ{i}", f"Zone {i} Level")])
            if device.has(f"remainingTimeHHZ{i}") and device.has(f"remainingTimeMMZ{i}"):
                appliances.extend([HonHobZoneCompositeTimer(hass, coordinator, entry, appliance, i, f"Zone {i} Timer")])


        await coordinator.async_request_refresh()

    async_add_entities(appliances)



class HonBaseMode(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "machMode", "Mode")
    
        if( self._type_id == APPLIANCE_TYPE.CLIMATE ):
            self.translation_key    = "climate_mode"

        if( self._type_id in (APPLIANCE_TYPE.WASHING_MACHINE, APPLIANCE_TYPE.WASH_DRYER)):
            self.translation_key    = "wash_mode"
            self._attr_icon         = "mdi:washing-machine"

        if( self._type_id == APPLIANCE_TYPE.DISH_WASHER ):
            self.translation_key    = "dishwasher_mode"
    
        if( self._type_id == APPLIANCE_TYPE.TUMBLE_DRYER ):
            self.translation_key    = "tumbledryer_mode"

        if( self._type_id == APPLIANCE_TYPE.PURIFIER ):
            self.translation_key    = "purifier_mode"

        if( self._type_id == APPLIANCE_TYPE.AIR_TO_WATER ):
            self.translation_key    = "air_to_water_mode"
            self._attr_icon         = "mdi:heat-pump-outline"

        if( self._type_id == APPLIANCE_TYPE.WATER_HEATER ):
            self.translation_key    = "water_heater_mode"
            self._attr_icon         = "mdi:water-boiler"

        if( self._type_id == APPLIANCE_TYPE.HW_WATER_HEATER ):
            self.translation_key    = "hw_water_heater_mode"
            self._attr_icon         = "mdi:water-boiler"


    def coordinator_update(self):
        mode = self._device.get("machMode")
        self._attr_native_value = f"{mode}"


class HonBaseProgramName(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "program_name", "Program name")
        
        self.translation_key = "programs_" + self._type_name.lower()
        self._attr_icon = "mdi:playlist-play"

    def coordinator_update(self):
        _LOGGER.debug(f"[{self._name}] All attributes: {self._device.attributes}")
        
        program_name = self._device.getProgramName()
        _LOGGER.debug(f"[{self._name}] getProgramName() returned: {program_name}")
        
        if program_name:
            self._attr_native_value = program_name
            self._attr_available = True
            _LOGGER.debug(f"[{self._name}] Program name set to: {program_name}")
        else:
            self._attr_native_value = "No program"
            self._attr_available = True
            _LOGGER.debug(f"[{self._name}] Program name set to: No program")


class HonBaseTemperature(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name) -> None:
        super().__init__(coordinator, appliance, key, name)

        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_device_class = SensorDeviceClass.TEMPERATURE
        self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS


class HonBaseHumidity(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, zone = "Z1", zone_name = "Zone 1") -> None:
        super().__init__(coordinator, appliance, "humidity" + zone, f"Humidity {zone_name}")

        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_device_class = SensorDeviceClass.HUMIDITY
        self._attr_native_unit_of_measurement = PERCENTAGE
        self._attr_icon = "mdi:water-percent"



class HonBaseInt(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name) -> None:
        super().__init__(coordinator, appliance, key, name)
        #self._attr_icon         = "mdi:washing-machine"


class HonBaseRemainingTime(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "remainingTimeMM", "Remaining time")

        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_native_unit_of_measurement = UnitOfTime.MINUTES
        self._attr_device_class = SensorDeviceClass.DURATION
        self._attr_icon = "mdi:progress-clock"

    def coordinator_update(self):
        delay           = 0
        remainingTime   = self._device.getInt("remainingTimeMM")
        if self._device.has("delayTime"):
            delay = self._device.getInt("delayTime")

        mach_mode = 0
        if self._device.has("machMode"):
            mach_mode = self._device.getInt("machMode")

        # Logic from WASHING_MACHINE implementation
        if( self._type_id == APPLIANCE_TYPE.WASHING_MACHINE ):
            if mach_mode in (1,6):
                self._attr_native_value = 0
            else:
                self._attr_native_value = remainingTime

        # Logic from WASH_DRYER implementation
        elif( self._type_id == APPLIANCE_TYPE.WASH_DRYER ):
            time = delay
            if mach_mode != 7:
                time = delay + remainingTime
            self._attr_native_value = time

        else:
            self._attr_native_value = delay + remainingTime


class HonBaseIndoorPM2p5(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "pm2p5ValueIndoor", "Indoor PM 2.5")

        self._attr_device_class = SensorDeviceClass.PM25
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_native_unit_of_measurement = UnitOfDensity.MICROGRAMS_PER_CUBIC_METER
        self._attr_icon = "mdi:blur"


class HonBaseIndoorPM10(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "pm10ValueIndoor", "Indoor PM 10")

        self._attr_device_class = SensorDeviceClass.PM10
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_native_unit_of_measurement = UnitOfDensity.MICROGRAMS_PER_CUBIC_METER
        self._attr_icon = "mdi:blur"


class HonBaseIndoorVOC(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "vocValueIndoor", "Indoor VOC")

        self._attr_icon         = "mdi:chemical-weapon"
        self.translation_key    = "voc" #APPLIANCE_TYPE.PURIFIER 

    def coordinator_update(self):
        voc = self._device.get("vocValueIndoor")
        self._attr_native_value = f"{voc}"


class HonBaseCOlevel(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "coLevel", "CO level")

        self._attr_device_class = SensorDeviceClass.CO2
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_native_unit_of_measurement = UnitOfRatio.PARTS_PER_MILLION
        self._attr_icon = "mdi:molecule-co2"


class HonBaseAIRquality(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "airQuality", "Air quality")

        self._attr_device_class = SensorDeviceClass.AQI
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:air-filter"


class HonBasePreFilter(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "preFilterStatus", "Pre filter")

        self._attr_native_unit_of_measurement = PERCENTAGE
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:air-filter"

    def coordinator_update(self):
        lifeperc = 100
        lifepercvaluee = self._device.getFloat("preFilterStatus")
        lifepercfinale = lifeperc - float(lifepercvaluee)
        self._attr_native_value = float(lifepercfinale)


class HonBaseMainFilter(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "mainFilterStatus", "Main filter")

        self._attr_native_unit_of_measurement = PERCENTAGE
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:air-filter"

    def coordinator_update(self):
        lifeperc = 100
        lifepercvaluee = self._device.getFloat("mainFilterStatus")
        lifepercfinale = lifeperc - float(lifepercvaluee)
        self._attr_native_value = float(lifepercfinale)


class HonBaseProgram(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "prCode", "Program code")

        #if( self._type_id == APPLIANCE_TYPE.TUMBLE_DRYER):
        #    self._attr_icon         = "mdi:tumble-dryer"
        #    self.translation_key    = "tumbledryer_program"

        #if( self._type_id == APPLIANCE_TYPE.OVEN):
        #    self.translation_key    = "oven_program"

        #if( self._type_id == APPLIANCE_TYPE.DISH_WASHER):
        #    ##some programs share id but parameters (T, W, time) might be differnet. Task develop parameter adjustment
        #   self.translation_key    = "dishwasher_program"

    def coordinator_update(self):
        program = self._device.get("prCode")
        self._attr_native_value = f"{program}"


class HonBaseProgramPhase(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "prPhase", "Program phase")

        if( self._type_id == APPLIANCE_TYPE.TUMBLE_DRYER ):
            self.translation_key    = "tumbledryer_program_phase"
            self._attr_icon         = "mdi:tumble-dryer"

        if( self._type_id in (APPLIANCE_TYPE.WASHING_MACHINE, APPLIANCE_TYPE.WASH_DRYER)):
            self.translation_key    = "wash_program_phase"
            self._attr_icon         = "mdi:washing-machine"

    def coordinator_update(self):
        programPhase = self._device.get("prPhase")
        self._attr_native_value = programPhase


class HonBaseProgramDuration(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "prTime", "Program duration")

        self._attr_native_unit_of_measurement = UnitOfTime.MINUTES
        self._attr_device_class = SensorDeviceClass.DURATION
        self._attr_icon = "mdi:timelapse"


class HonBaseDryLevel(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "dryLevel", "Dry level")

        self._attr_icon         = "mdi:hair-dryer"
        self.translation_key    = "dry_level"

    def coordinator_update(self):
        drylevel = self._device.get("dryLevel")
        self._attr_native_value = f"{drylevel}"


class HonBaseRawLevel(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name, icon) -> None:
        super().__init__(coordinator, appliance, key, name)

        self._attr_icon = icon

    def coordinator_update(self):
        self._attr_native_value = f"{self._device.get(self._key)}"


class HonBaseStart(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "", "Start time")

        self._attr_device_class = SensorDeviceClass.TIMESTAMP
        self._attr_icon = "mdi:clock-start"

    def coordinator_update(self):

        if(not hasattr(self, "_on")):
            self._on = False

        previous = self._on
        if self._device.has("onOffStatus"):
            self._on = self._device.get("onOffStatus") == "1"
        else:
            self._on = self._device.get("attributes.lastConnEvent.category") == "CONNECTED"

        delay = 0
        if self._device.has("delayTime"):
            delay = self._device.getInt("delayTime")

        if delay == 0:
            if self._on is True and previous is False:
                self._attr_native_value = datetime.now(timezone.utc).replace(second=0)
            elif self._on is False:
                self._attr_native_value = None

        else:
            self._attr_native_value = datetime.now(timezone.utc).replace(
                second=0
            ) + timedelta(minutes=delay)



class HonBaseEnd(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "", "End time")

        self._attr_device_class = SensorDeviceClass.TIMESTAMP
        self._attr_icon = "mdi:clock-end"

    def coordinator_update(self):

        if(not hasattr(self, "_on")):
            self._on = False
            
        if self._device.has("onOffStatus"):
            self._on = self._device.get("onOffStatus") == "1"
        else:
            self._on = self._device.get("attributes.lastConnEvent.category") == "CONNECTED"


        delay = 0
        if self._device.has("delayTime"):
            delay = self._device.getInt("delayTime")
        remaining = self._device.getInt("remainingTimeMM")

        if remaining == 0:
            self._attr_native_value = None
            return
        if self._on is False:
            self._attr_native_value = None
            return

        self._attr_available = True
        self._attr_native_value = datetime.now(timezone.utc).replace(second=0) + timedelta(minutes=delay + remaining)


##############################################################################

class HonBaseMeanWaterConsumption(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "", "Mean water consumption")

        self._attr_native_unit_of_measurement = UnitOfVolume.LITERS
        self._attr_device_class = SensorDeviceClass.WATER
        self._attr_icon = "mdi:water-sync"

        #TODO: keys totalWashCycle, totalWaterUsed must be in the list

    def coordinator_update(self):
        if self._device.getInt("totalWashCycle")-1 <= 0:
            self._attr_native_value = None
        else:
            self._attr_native_value = round((self._device.getFloat("totalWaterUsed") ) /(self._device.getFloat("totalWashCycle")-1),2)


class HonBaseTotalElectricityUsed(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "totalElectricityUsed", "Total electricity used")

        self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
        self._attr_device_class = SensorDeviceClass.ENERGY
        self._attr_state_class = SensorStateClass.TOTAL
        self._attr_icon = "mdi:connection"

    def coordinator_update(self):
        self._attr_native_value = self._device.getFloat("totalElectricityUsed")


class HonBaseTotalWashCycle(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "totalWashCycle", "Total wash cycle")

        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_icon = "mdi:counter"

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("totalWashCycle")-1


class HonBaseTotalWaterUsed(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "totalWaterUsed", "Total water used")

        self._attr_native_unit_of_measurement = UnitOfVolume.LITERS
        self._attr_device_class = SensorDeviceClass.WATER
        self._attr_state_class = SensorStateClass.TOTAL
        self._attr_icon = "mdi:water-pump"

    def coordinator_update(self):
        self._attr_native_value = self._device.getFloat("totalWaterUsed") / divider


class HonBaseWeight(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "actualWeight", "Estimated weight")

        self._attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS
        self._attr_device_class = SensorDeviceClass.WEIGHT
        self._attr_icon = "mdi:weight-kilogram"

    def coordinator_update(self):
        self._attr_native_value = self._device.getFloat("actualWeight")


class HonBaseCurrentWaterUsed(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "currentWaterUsed", "Current water used")

        self._attr_native_unit_of_measurement = UnitOfVolume.LITERS
        self._attr_device_class = SensorDeviceClass.WATER
        self._attr_state_class = SensorStateClass.TOTAL
        self._attr_icon = "mdi:water"

    def coordinator_update(self):
        #self._attr_native_value = self._device.get("currentWaterUsed")
        self._attr_native_value = self._device.getFloat("currentWaterUsed") / divider


class HonBaseError(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key="errors") -> None:
        super().__init__(coordinator, appliance, key, "Error")

        self.translation_key    = "error"

        self._attr_icon = "mdi:math-log"
        if( self._type_id == APPLIANCE_TYPE.WASHING_MACHINE ):
            self.translation_key    = "washingmachine_error"

    def coordinator_update(self):
        error = self._device.get(self._key)
        self._attr_native_value = f"{error}"


class HonBaseCurrentElectricityUsed(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "currentElectricityUsed", "Current electricity used")

        #self._attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
        #self._attr_device_class = SensorDeviceClass.POWER
        #self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
        self._attr_device_class = SensorDeviceClass.ENERGY
        self._attr_state_class = SensorStateClass.TOTAL
        self._attr_icon = "mdi:lightning-bolt"

    def coordinator_update(self):
        #self._attr_native_value = self._device.get("currentElectricityUsed")
        self._attr_native_value = self._device.getFloat("currentElectricityUsed") / divider


class HonBaseSpinSpeed(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "spinSpeed", "Spin speed")

        self._attr_native_unit_of_measurement = REVOLUTIONS_PER_MINUTE
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:speedometer"

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("spinSpeed")

        if( self._type_id == APPLIANCE_TYPE.WASHING_MACHINE ):
            if self._device.get("machMode") in ("1","6"):
                self._attr_native_value = 0


class HonBaseVolume(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "volume", "Volume")

        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:volume-high"
        self._attr_native_unit_of_measurement = PERCENTAGE

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("volume")


class HonBaseDisplayedApp(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "displayedApp", "Displayed app")

        self._attr_icon = "mdi:application"

    def coordinator_update(self):
        app = self._device.get("displayedApp")
        self._attr_native_value = f"{app}"


class HonBaseProgramsCounter(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "statistics.programsCounter", "Total programs")

        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_icon = "mdi:counter"

    def coordinator_update(self):
        value = self._device.get("statistics.programsCounter")
        if value is not None:
            self._attr_native_value = int(value)


class HonBaseTemperatureCounter(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name) -> None:
        super().__init__(coordinator, appliance, key, name)

        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_icon = "mdi:counter"

    def coordinator_update(self):
        try:
            self._attr_native_value = int(self._device.get(self._key))
        except (TypeError, ValueError):
            self._attr_native_value = None


class HonBaseTotalCycles(HonBaseSensorEntity):
    """Lifetime cycles, the sum of the temperature counters kept by the appliance."""
    BANDS = ("temp0to30", "temp40", "temp60to90", "temp45to55", "temp60to65", "temp70to75")

    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "totalCycles", "Total cycles")

        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_icon = "mdi:counter"

    def coordinator_update(self):
        values = [self._device.get(key) for key in self.BANDS]
        try:
            values = [int(value) for value in values if value is not None]
        except (TypeError, ValueError):
            values = []
        self._attr_native_value = sum(values) if values else None


class HonBaseProgramCycles(HonBaseTemperatureCounter):
    """Cycles of one selector position. Some washers wrap this counter at 256."""
    def __init__(self, hass, coordinator, entry, appliance, position, programs) -> None:
        name = " / ".join(program.replace("_", " ").capitalize() for program in programs)
        super().__init__(hass, coordinator, entry, appliance, f"program{position}", f"{name} cycles")

        self._attr_entity_registry_enabled_default = False
        self._attr_extra_state_attributes = {"position": position, "programs": programs}


class HonBaseMostUsedProgram(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "statistics.mostUsedPrograms", "Most used program")

        self.translation_key = "programs_" + self._type_name.lower()
        self._attr_icon = "mdi:star"

    def coordinator_update(self):
        programs = {
            item["programName"].split(".")[-1].lower(): item.get("count")
            for item in self._device.get("statistics.mostUsedPrograms") or []
            if item.get("programName")
        }
        self._attr_native_value = next(iter(programs), None)
        self._attr_extra_state_attributes = {"programs": programs}


class HonBaseMaintenance(HonBaseSensorEntity):
    """Cycles left until a cleaning is due. A negative value means it is overdue."""
    def __init__(self, hass, coordinator, entry, appliance, key, name, icon) -> None:
        super().__init__(coordinator, appliance, f"maintenance.{key}", name)

        self._attr_native_unit_of_measurement = "cycles"
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = icon

    def coordinator_update(self):
        counter = self._device.get(self._key) or {}
        self._attr_native_value = counter.get("remaining")
        self._attr_extra_state_attributes = {
            "cycles_since_cleaning": counter.get("count"),
            "cleaning_interval": counter.get("tot"),
        }


class HonBaseTimestamp(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name, icon, enabled=True) -> None:
        super().__init__(coordinator, appliance, key, name)

        self._attr_device_class = SensorDeviceClass.TIMESTAMP
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_entity_registry_enabled_default = enabled
        self._attr_icon = icon

    def coordinator_update(self):
        value = dt_util.parse_datetime(str(self._device.get(self._key)))
        self._attr_native_value = value if value and value.tzinfo else None


class HonBaseCurrentCycleTime(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "currentCycleTime", "Current cycle time")

        self._attr_icon = "mdi:timer-outline"
        self._attr_entity_registry_enabled_default = False


class HonBaseCurrentWashCycle(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "currentWashCycle", "Current wash cycle")

        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_icon = "mdi:counter"

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("currentWashCycle")


class HonBaseDetergentPercent(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "detergentPercent", "Detergent level")

        self._attr_native_unit_of_measurement = PERCENTAGE
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:bottle-tonic"

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("detergentPercent")


class HonBaseDetergentWeight(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name) -> None:
        super().__init__(coordinator, appliance, key, name)

        self._attr_native_unit_of_measurement = UnitOfMass.GRAMS
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:bottle-tonic"

    def coordinator_update(self):
        self._attr_native_value = self._device.getFloat(self._key)


class HonBaseWaterHardness(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "waterHard", "Water hardness")

        self._attr_icon = "mdi:water-opacity"

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("waterHard")


class HonBaseDelayTime(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "delayTime", "Delay time")

        self._attr_native_unit_of_measurement = UnitOfTime.MINUTES
        self._attr_device_class = SensorDeviceClass.DURATION
        self._attr_icon = "mdi:timer-sand"

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("delayTime")


class HonBasePower(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "power", "Power")

        self._attr_native_unit_of_measurement = UnitOfPower.WATT
        self._attr_device_class = SensorDeviceClass.POWER
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:lightning-bolt"

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("power")


class HonBaseWorkTime(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "totalWorkTime", "Total work time")

        self._attr_native_unit_of_measurement = UnitOfTime.MINUTES
        self._attr_device_class = SensorDeviceClass.DURATION
        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_icon = "mdi:timer-cog"

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("totalWorkTime")


class HonHobZoneLevel(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, key, name) -> None:
        super().__init__(coordinator, appliance, key, name)
        self._attr_icon = "mdi:stove"
        self._attr_state_class = SensorStateClass.MEASUREMENT

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt(self._key)


class HonHobZoneCompositeTimer(HonBaseSensorEntity):
    def __init__(self, hass, coordinator, entry, appliance, zone_number, name) -> None:
        self._zone_number = zone_number

        super().__init__(coordinator, appliance, f"remainingTimeMMZ{zone_number}", name)
        self._attr_icon = "mdi:timer-outline"
        self._attr_native_unit_of_measurement = "min"
        self._attr_state_class = SensorStateClass.MEASUREMENT

    def coordinator_update(self):
        hours = self._device.getInt(f"remainingTimeHHZ{self._zone_number}")
        minutes = self._device.getInt(f"remainingTimeMMZ{self._zone_number}")
        
        # Adds hours and minutes (HH * 60 + MM)
        self._attr_native_value = (hours * 60) + minutes


class HonBaseWaterLevel(HonBaseSensorEntity):
    """Hot water level in display bars (0-12 on the HP150M8-9), relative to the setpoint."""
    def __init__(self, hass, coordinator, entry, appliance) -> None:
        super().__init__(coordinator, appliance, "remainingWaterLevel", "Hot water level")

        # Named relative to the device, so it does not depend on the appliance nickname.
        self._attr_has_entity_name = True
        self._attr_name = "Hot water level"
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:water-percent"

    def coordinator_update(self):
        self._attr_native_value = self._device.getInt("remainingWaterLevel")


class HonBaseEnergyList(HonBaseSensorEntity):
    """kWh from a semicolon separated list reported by HW water heaters.

    Yearly lists end with the current year. Monthly lists have one entry per
    calendar month (January first).
    """
    def __init__(self, hass, coordinator, entry, appliance, key, name, monthly) -> None:
        self._monthly = monthly
        super().__init__(coordinator, appliance, key, name)

        # Named relative to the device, so it does not depend on the appliance nickname.
        self._attr_has_entity_name = True
        self._attr_name = name
        self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
        self._attr_device_class = SensorDeviceClass.ENERGY
        self._attr_state_class = SensorStateClass.TOTAL_INCREASING

    def coordinator_update(self):
        values = str(self._device.get(self._key) or "").split(";")
        try:
            value = values[dt_util.now().month - 1] if self._monthly else values[-1]
            self._attr_native_value = float(value)
        except (IndexError, ValueError):
            self._attr_native_value = None
