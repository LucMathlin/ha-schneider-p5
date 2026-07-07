"""Binary sensor platform for the PowerLogic P5 integration (design §6.3).

Creates digital-input bit sensors (DI1–40 across registers 2006/2007/2008),
switchgear object-state sensors, the alive watchdog sensor, and Ethernet link
sensors, all gated by the capability profile (Req 11, 12, 13).
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    LINK_UP,
    OBJECT_POSITION_MAP,
    OBJECT_STATE_CLOSED,
    REMOTE_LOCAL_LOCAL,
)
from .coordinator import FastCoordinator
from .entity import P5Entity, build_device_info
from .models import CapabilityProfile


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create binary sensors gated by the capability profile (Req 3.2)."""
    store = hass.data[DOMAIN][entry.entry_id]
    fast: FastCoordinator = store["fast_coordinator"]
    profile: CapabilityProfile = store["profile"]
    device_info = build_device_info(entry)

    entities: list[P5Entity] = []

    # --- Digital inputs DI1..N (Req 11; note N4) ---
    # DI1–16 read di_low (reg 2006), DI17–32 read di_high (reg 2007),
    # DI33–40 read di_ext (reg 2008). Bit position: (n-1) % 16 for DI1–32,
    # (n-33) for DI33–40 (design §6.3).
    for n in range(1, profile.digital_input_count + 1):
        if n <= 16:
            data_key, bit = "di_low", n - 1
        elif n <= 32:
            data_key, bit = "di_high", n - 17
        else:
            data_key, bit = "di_ext", n - 33
        entities.append(
            P5DigitalInput(fast, entry, device_info, n, data_key, bit)
        )

    # --- Switchgear object states 1–4 (Req 12) ---
    for obj in range(1, profile.object_count + 1):
        entities.append(P5ObjectState(fast, entry, device_info, obj))

    # --- Alive watchdog (Req 13.1) ---
    entities.append(P5AliveSensor(fast, entry, device_info))

    # --- Ethernet link status (Req 13.3): port 1 always, port 2 on P5x30 ---
    entities.append(
        P5EthernetLink(fast, entry, device_info, 1, "eth1_link")
    )
    if profile.ethernet_port_count == 2:
        entities.append(
            P5EthernetLink(fast, entry, device_info, 2, "eth2_link")
        )

    # --- Remote/Local state (all models, comms reference §11 reg 2302) ---
    entities.append(P5RemoteLocal(fast, entry, device_info))

    async_add_entities(entities)


class P5DigitalInput(P5Entity, BinarySensorEntity):
    """One digital input decoded from a bitmask bit (Req 11.2–11.4)."""

    def __init__(
        self,
        fast: FastCoordinator,
        entry: ConfigEntry,
        device_info,
        index: int,
        data_key: str,
        bit: int,
    ) -> None:
        """Initialise a DI entity for channel ``index``."""
        super().__init__(fast, fast, entry, device_info, f"di_{index}")
        self._attr_translation_key = "digital_input"
        self._attr_translation_placeholders = {"number": str(index)}
        self._data_key = data_key
        self._bit = bit

    @property
    def available(self) -> bool:
        """Require the backing bitmask key to be present (Req 17.2)."""
        data = self.coordinator.data
        return super().available and data is not None and self._data_key in data

    @property
    def is_on(self) -> bool | None:
        """Return True when the DI bit is set (1 = closed) (Req 11.3, 11.4)."""
        data = self.coordinator.data
        if data is None or self._data_key not in data:
            return None
        return bool(data[self._data_key] & (1 << self._bit))


class P5ObjectState(P5Entity, BinarySensorEntity):
    """A switchgear object position sensor (Req 12.3–12.5)."""

    def __init__(
        self,
        fast: FastCoordinator,
        entry: ConfigEntry,
        device_info,
        obj: int,
    ) -> None:
        """Initialise object-state entity for object ``obj`` (object 1 = CB)."""
        super().__init__(fast, fast, entry, device_info, f"object_{obj}")
        # Object 1 is the circuit breaker by default (Req 12.2).
        self._attr_translation_key = "object_cb" if obj == 1 else "object_state"
        self._attr_translation_placeholders = {"number": str(obj)}
        self._data_key = f"obj{obj}"

    @property
    def available(self) -> bool:
        """Require the object-state key to be present (Req 17.2)."""
        data = self.coordinator.data
        return super().available and data is not None and self._data_key in data

    @property
    def is_on(self) -> bool | None:
        """Return True when the object is closed (raw value 1) (Req 12.3, 12.4).

        A binary_sensor is two-state; the raw 0/1/2 position (including the
        undefined value 2) is exposed via extra state attributes (Req 12.5).
        """
        data = self.coordinator.data
        if data is None or self._data_key not in data:
            return None
        return data[self._data_key] == OBJECT_STATE_CLOSED

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Expose the raw position so the undefined state is observable (Req 12.5)."""
        data = self.coordinator.data
        if data is None or self._data_key not in data:
            return None
        raw = data[self._data_key]
        return {
            "raw_position": raw,
            "position": OBJECT_POSITION_MAP.get(raw, "undefined"),
        }


class P5AliveSensor(P5Entity, BinarySensorEntity):
    """Relay alive connectivity sensor (Req 13.1).

    This is the one entity that stays visible while the relay is not alive, so
    the not-alive condition is observable; its availability is tied only to the
    coordinator's last cycle, not to ``relay_alive`` (design §6.3).
    """

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(
        self,
        fast: FastCoordinator,
        entry: ConfigEntry,
        device_info,
    ) -> None:
        """Initialise the alive sensor."""
        super().__init__(fast, fast, entry, device_info, "alive")
        self._attr_translation_key = "alive"

    @property
    def available(self) -> bool:
        """Stay available whenever the fast poll succeeds, even if not alive."""
        return self.coordinator.last_update_success

    @property
    def is_on(self) -> bool:
        """Return the watchdog's alive state (Req 13.1)."""
        return self._fast.relay_alive


class P5EthernetLink(P5Entity, BinarySensorEntity):
    """Ethernet port link-status sensor (Req 13.3)."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(
        self,
        fast: FastCoordinator,
        entry: ConfigEntry,
        device_info,
        port: int,
        data_key: str,
    ) -> None:
        """Initialise the Ethernet link sensor for ``port``."""
        super().__init__(fast, fast, entry, device_info, data_key)
        self._attr_translation_key = "ethernet_link"
        self._attr_translation_placeholders = {"number": str(port)}
        self._data_key = data_key

    @property
    def available(self) -> bool:
        """Require the link key to be present (Req 17.2)."""
        data = self.coordinator.data
        return super().available and data is not None and self._data_key in data

    @property
    def is_on(self) -> bool | None:
        """Return True when the link is up (register value 1) (Req 13.3)."""
        data = self.coordinator.data
        if data is None or self._data_key not in data:
            return None
        return data[self._data_key] == LINK_UP


class P5RemoteLocal(P5Entity, BinarySensorEntity):
    """Remote/Local state sensor (comms reference §11, reg 2302).

    is_on = True means the relay is in Local mode (register value 1).
    is_on = False means the relay is in Remote mode (register value 0).

    When Local, the relay rejects SCADA control commands (CB open/close)
    with Modbus exception code 7 (NAK). Exposing this state lets the user
    see at a glance whether commands will be accepted.
    """

    def __init__(
        self,
        fast: FastCoordinator,
        entry: ConfigEntry,
        device_info,
    ) -> None:
        """Initialise the Remote/Local sensor."""
        super().__init__(fast, fast, entry, device_info, "remote_local")
        self._attr_translation_key = "remote_local"

    @property
    def available(self) -> bool:
        """Require the remote_local key to be present."""
        data = self.coordinator.data
        return super().available and data is not None and "remote_local" in data

    @property
    def is_on(self) -> bool | None:
        """Return True when in Local mode (register value 1)."""
        data = self.coordinator.data
        if data is None or "remote_local" not in data:
            return None
        return data["remote_local"] == REMOTE_LOCAL_LOCAL
