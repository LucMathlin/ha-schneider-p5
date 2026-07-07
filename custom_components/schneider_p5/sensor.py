"""Sensor platform for the PowerLogic P5 integration (design §6.2).

Builds numeric and enumerated sensors from the capability profile and the
design's sensor table. Slow-coordinator sensors carry measurements; fast-
coordinator sensors carry the mode-of-use and fault diagnostics (Req 6–10, 13).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfReactivePower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN, MODE_MAP, MODE_OPTIONS, UNIT_KVA, UNIT_PERCENT_VN
from .coordinator import FastCoordinator, SlowCoordinator
from .entity import P5Entity, build_device_info
from .models import CapabilityProfile


@dataclass(frozen=True, kw_only=True)
class P5SensorDescription(SensorEntityDescription):
    """Describes a P5 sensor and how it maps to coordinator data (design §6.2)."""

    data_key: str  # key in the serving coordinator's data dict
    use_slow: bool  # True → SlowCoordinator, False → FastCoordinator
    gating: Callable[[CapabilityProfile], bool]  # capability gate
    value_fn: Callable[[Any], Any] | None = None  # optional value transform


# Gate helpers (design §6.2 gating column).
def _always(_: CapabilityProfile) -> bool:
    return True


SENSOR_DESCRIPTIONS: tuple[P5SensorDescription, ...] = (
    # --- Phase currents (Req 6) ---
    P5SensorDescription(
        key="current_ia",
        translation_key="current_ia",
        data_key="ia",
        use_slow=True,
        gating=lambda p: p.phase_current,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="current_ib",
        translation_key="current_ib",
        data_key="ib",
        use_slow=True,
        gating=lambda p: p.phase_current,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="current_ic",
        translation_key="current_ic",
        data_key="ic",
        use_slow=True,
        gating=lambda p: p.phase_current,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Neutral currents (Req 7) ---
    P5SensorDescription(
        key="current_in_meas",
        translation_key="current_in_meas",
        data_key="in_meas",
        use_slow=True,
        gating=lambda p: p.neutral_current,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="current_in_sens",
        translation_key="current_in_sens",
        data_key="in_sens",
        use_slow=True,
        gating=lambda p: p.neutral_current,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Phase voltages (Req 8.1, 8.4, 8.5) ---
    P5SensorDescription(
        key="voltage_va",
        translation_key="voltage_va",
        data_key="va",
        use_slow=True,
        gating=lambda p: p.phase_voltage,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="voltage_vb",
        translation_key="voltage_vb",
        data_key="vb",
        use_slow=True,
        gating=lambda p: p.phase_voltage,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="voltage_vc",
        translation_key="voltage_vc",
        data_key="vc",
        use_slow=True,
        gating=lambda p: p.phase_voltage,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Line voltages (Req 8.1) ---
    P5SensorDescription(
        key="voltage_vab",
        translation_key="voltage_vab",
        data_key="vab",
        use_slow=True,
        gating=lambda p: p.line_voltage,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="voltage_vbc",
        translation_key="voltage_vbc",
        data_key="vbc",
        use_slow=True,
        gating=lambda p: p.line_voltage,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="voltage_vca",
        translation_key="voltage_vca",
        data_key="vca",
        use_slow=True,
        gating=lambda p: p.line_voltage,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Residual voltage VN (% Vn) — no voltage device class (Req 8.2, 8.6, 8.8) ---
    P5SensorDescription(
        key="voltage_vn",
        translation_key="voltage_vn",
        data_key="vn",
        use_slow=True,
        gating=lambda p: p.neutral_voltage,
        device_class=None,
        native_unit_of_measurement=UNIT_PERCENT_VN,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Frequency (Req 9) ---
    P5SensorDescription(
        key="frequency",
        translation_key="frequency",
        data_key="frequency",
        use_slow=True,
        gating=lambda p: p.frequency,
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Power & energy (Req 10) ---
    P5SensorDescription(
        key="power_active",
        translation_key="power_active",
        data_key="p_active",
        use_slow=True,
        gating=lambda p: p.power_energy,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="power_reactive",
        translation_key="power_reactive",
        data_key="q_reactive",
        use_slow=True,
        gating=lambda p: p.power_energy,
        device_class=SensorDeviceClass.REACTIVE_POWER,
        native_unit_of_measurement=UnitOfReactivePower.KILO_VOLT_AMPERE_REACTIVE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="power_apparent",
        translation_key="power_apparent",
        data_key="s_apparent",
        use_slow=True,
        gating=lambda p: p.power_energy,
        device_class=SensorDeviceClass.APPARENT_POWER,
        native_unit_of_measurement=UNIT_KVA,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="power_factor",
        translation_key="power_factor",
        data_key="power_factor",
        use_slow=True,
        gating=lambda p: p.power_energy,
        device_class=SensorDeviceClass.POWER_FACTOR,
        native_unit_of_measurement=None,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="cosphi",
        translation_key="cosphi",
        data_key="cosphi",
        use_slow=True,
        gating=lambda p: p.power_energy,
        device_class=None,
        native_unit_of_measurement=None,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="energy_import",
        translation_key="energy_import",
        data_key="eimp",
        use_slow=True,
        gating=lambda p: p.power_energy,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    P5SensorDescription(
        key="energy_export",
        translation_key="energy_export",
        data_key="eexp",
        use_slow=True,
        gating=lambda p: p.power_energy,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    # --- Diagnostics: created for every model (Req 13.5) ---
    P5SensorDescription(
        key="mode_of_use",
        translation_key="mode_of_use",
        data_key="mode_of_use",
        use_slow=False,
        gating=_always,
        device_class=SensorDeviceClass.ENUM,
        options=MODE_OPTIONS,
        value_fn=lambda v: MODE_MAP.get(v, "unknown"),
    ),
    P5SensorDescription(
        key="fault_last_value",
        translation_key="fault_last_value",
        data_key="fault_last",
        use_slow=False,
        gating=_always,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="fault_i1_value",
        translation_key="fault_i1_value",
        data_key="fault_i1",
        use_slow=False,
        gating=_always,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    P5SensorDescription(
        key="fault_in1_current",
        translation_key="fault_in1_current",
        data_key="fault_in1",
        use_slow=False,
        gating=_always,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create sensor entities gated by the capability profile (Req 3.2)."""
    store = hass.data[DOMAIN][entry.entry_id]
    fast: FastCoordinator = store["fast_coordinator"]
    slow: SlowCoordinator | None = store["slow_coordinator"]
    profile: CapabilityProfile = store["profile"]
    device_info = build_device_info(entry)

    entities: list[P5Sensor] = []
    for desc in SENSOR_DESCRIPTIONS:
        if not desc.gating(profile):
            continue
        coordinator: DataUpdateCoordinator = slow if desc.use_slow else fast
        if coordinator is None:
            # Slow-gated sensor without a slow coordinator should not happen
            # because gating mirrors has_analogue, but guard defensively.
            continue
        entities.append(P5Sensor(coordinator, fast, entry, device_info, desc))

    async_add_entities(entities)


class P5Sensor(P5Entity, SensorEntity):
    """A single P5 sensor backed by a coordinator data key (design §6.2)."""

    entity_description: P5SensorDescription

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        fast: FastCoordinator,
        entry: ConfigEntry,
        device_info,
        description: P5SensorDescription,
    ) -> None:
        """Initialise the sensor with its description (Req 19.6)."""
        super().__init__(coordinator, fast, entry, device_info, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Per-register availability on top of base gating (Req 17.2; design §6.2)."""
        data = self.coordinator.data
        return (
            super().available
            and data is not None
            and self.entity_description.data_key in data
            and data[self.entity_description.data_key] is not None
        )

    @property
    def native_value(self) -> Any:
        """Return the decoded state from coordinator data (Req 4.10)."""
        data = self.coordinator.data
        if data is None:
            return None
        value = data.get(self.entity_description.data_key)
        if value is None:
            return None
        if self.entity_description.value_fn is not None:
            return self.entity_description.value_fn(value)
        return value
