"""Base entity and device-info helper for the PowerLogic P5 integration.

Centralises device grouping, unique-id construction and availability gating so
every concrete entity behaves identically (design §6.1, §9; Req 5.4, 17, 19).
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import CONF_MODEL, CONF_NAME, DOMAIN, MANUFACTURER, MODEL_DISPLAY
from .coordinator import FastCoordinator


def effective_name(entry: ConfigEntry) -> str:
    """Return the effective relay name (options override data) (Req 18.4, 19.2; Property 9)."""
    return entry.options.get(CONF_NAME, entry.data[CONF_NAME])


def build_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Build the single DeviceInfo shared by every entity of one relay (design §9)."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},  # Req 19.1, 19.6
        name=effective_name(entry),  # Req 19.2, 18.4
        manufacturer=MANUFACTURER,  # Req 19.3
        model=MODEL_DISPLAY[entry.data[CONF_MODEL]],  # Req 19.4
    )


class P5Entity(CoordinatorEntity[DataUpdateCoordinator]):
    """Base class for all P5 entities (design §6.1)."""

    _attr_has_entity_name = True  # entity name composes with the device name

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        fast_coordinator: FastCoordinator,
        entry: ConfigEntry,
        device_info: DeviceInfo,
        entity_key: str,
    ) -> None:
        """Register with the serving coordinator and set identity/device info."""
        super().__init__(coordinator)
        self._fast = fast_coordinator  # for relay_alive watchdog (Req 5.4)
        self._entry = entry
        self._attr_device_info = device_info  # shared DeviceInfo (Req 19.5)
        self._attr_unique_id = f"{entry.entry_id}_{entity_key}"  # Req 19.6, Property 8
        self._entity_key = entity_key

    @property
    def available(self) -> bool:
        """Available only when the serving coordinator succeeded and the relay is alive.

        (Req 5.4, 17.1, 17.3; Property 5.)
        """
        return self.coordinator.last_update_success and self._fast.relay_alive

    @callback
    def _handle_coordinator_update(self) -> None:
        """Write the refreshed state and re-evaluate availability (Req 4.10, 17.4)."""
        self.async_write_ha_state()
