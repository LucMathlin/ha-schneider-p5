"""Config-entry diagnostics dump for support (design §2 file structure).

Optional file carrying no requirement; exposes the derived profile, the
initialised scaling factors, and the latest coordinator data for troubleshooting.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_HOST, CONF_MODEL, CONF_PORT, CONF_UNIT_ID, DOMAIN
from .coordinator import SlowCoordinator


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    store = hass.data[DOMAIN][entry.entry_id]
    fast = store["fast_coordinator"]
    slow: SlowCoordinator | None = store["slow_coordinator"]
    profile = store["profile"]

    diag: dict[str, Any] = {
        "config": {
            "model": entry.data[CONF_MODEL],
            "host": entry.data[CONF_HOST],
            "port": entry.data[CONF_PORT],
            "unit_id": entry.data[CONF_UNIT_ID],
        },
        "profile": asdict(profile),
        "fast": {
            "relay_alive": fast.relay_alive,
            "last_update_success": fast.last_update_success,
            "data": fast.data,
        },
    }
    if slow is not None:
        diag["slow"] = {
            "last_update_success": slow.last_update_success,
            "scaling": {
                "volt_scale": slow.volt_scale,
                "power_scale": slow.power_scale,
                "freq_scale": slow.freq_scale,
                "pf_scale": slow.pf_scale,
            },
            "data": slow.data,
        }
    return diag
