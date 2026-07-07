"""Button platform for CB control (design §6.4; Req 14, 15, 16).

Open CB / Close CB buttons are created only when ``cb_control`` is enabled
(Req 14.2, 14.4). Each press performs the Select-Before-Operate sequence for
Object 1 over Modbus (comms reference §6): write the select register, then write
the execute register with FC06.
"""

from __future__ import annotations

import logging

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CB_WRITE_VALUE,
    CONF_CB_CONTROL,
    CONF_HOST,
    CONF_UNIT_ID,
    DOMAIN,
    REG_CB_CANCEL,
    REG_CB_CLOSE_SELECT,
    REG_CB_OPEN_SELECT,
    wire,
)
from .coordinator import FastCoordinator
from .entity import P5Entity, build_device_info
from .modbus import cb_select_before_operate, write_register

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create CB buttons only when CB control is enabled (Req 14.2, 14.4)."""
    if not entry.data.get(CONF_CB_CONTROL):
        return

    store = hass.data[DOMAIN][entry.entry_id]
    fast: FastCoordinator = store["fast_coordinator"]
    client: AsyncModbusTcpClient = store["client"]
    device_info = build_device_info(entry)

    async_add_entities(
        [
            P5OpenCBButton(fast, client, entry, device_info),
            P5CloseCBButton(fast, client, entry, device_info),
        ]
    )


class _P5CBButton(P5Entity, ButtonEntity):
    """Base class for the SBO CB control buttons (design §6.4)."""

    # A breaker open/close has no matching ButtonDeviceClass (design §6.4).
    _attr_device_class = None

    def __init__(
        self,
        fast: FastCoordinator,
        client: AsyncModbusTcpClient,
        entry: ConfigEntry,
        device_info,
        entity_key: str,
    ) -> None:
        """Initialise a CB button served by the FastCoordinator."""
        super().__init__(fast, fast, entry, device_info, entity_key)
        self._client = client

    async def _safe_cancel(self, unit_id: int) -> None:
        """Best-effort cancel of a pending SBO selection (comms reference §6)."""
        try:
            await write_register(self._client, wire(REG_CB_CANCEL), CB_WRITE_VALUE, unit_id)
        except ModbusException:
            # Swallow: cancel is cleanup only; a lingering selection expires in 60 s.
            _LOGGER.debug(
                "P5 %s: SBO cancel write failed (selection will expire)",
                self._entry.data[CONF_HOST],
            )

    async def _execute_sbo(self, select_register: int, command: str) -> None:
        """Run the select-then-execute sequence and refresh on success.

        Delegates the select → delay → execute sequence to
        :func:`cb_select_before_operate`, which performs it as a single atomic
        transaction holding the shared client lock for its whole duration (FC06,
        comms reference §6) so no coordinator poll can interleave between arming
        and firing. On any Modbus error (including a rejected select, which
        aborts before execute is sent), logs at ERROR, attempts a best-effort
        cancel, and raises HomeAssistantError (Req 15.3, 16.3).
        """
        host = self._entry.data[CONF_HOST]
        unit_id = self._entry.data[CONF_UNIT_ID]
        _LOGGER.info("P5 %s (unit %s): %s command issued", host, unit_id, command)
        try:
            await cb_select_before_operate(self._client, select_register, unit_id)
        except ModbusException as err:
            _LOGGER.error("P5 %s (unit %s): %s failed: %s", host, unit_id, command, err)
            # The atomic helper released the lock in its finally before raising,
            # so this cancel write can acquire the lock and run (comms reference §6).
            await self._safe_cancel(unit_id)
            raise HomeAssistantError(f"{command} failed: {err}") from err
        # Prompt the Fast_Coordinator so the CB object-state updates (Req 15.4, 16.4).
        await self.coordinator.async_request_refresh()


class P5OpenCBButton(_P5CBButton):
    """Open the circuit breaker via SBO (Req 15)."""

    def __init__(self, fast, client, entry, device_info) -> None:
        """Initialise the Open CB button."""
        super().__init__(fast, client, entry, device_info, "cb_open")
        self._attr_translation_key = "cb_open"

    async def async_press(self) -> None:
        """Issue the Open CB command (Req 15.1)."""
        await self._execute_sbo(REG_CB_OPEN_SELECT, "Open CB")


class P5CloseCBButton(_P5CBButton):
    """Close the circuit breaker via SBO (Req 16)."""

    def __init__(self, fast, client, entry, device_info) -> None:
        """Initialise the Close CB button."""
        super().__init__(fast, client, entry, device_info, "cb_close")
        self._attr_translation_key = "cb_close"

    async def async_press(self) -> None:
        """Issue the Close CB command (Req 16.1)."""
        await self._execute_sbo(REG_CB_CLOSE_SELECT, "Close CB")
