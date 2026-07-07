"""The Schneider Electric PowerLogic P5 integration (design §10, Req 21).

Entry setup derives the capability profile, opens one shared Modbus client,
creates the fast (and, where applicable, slow) coordinators, performs the
scaling-register initialisation, and forwards the platforms.
"""

from __future__ import annotations

import logging

from pymodbus.client import AsyncModbusTcpClient

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_HOST,
    CONF_MODEL,
    CONF_PORT,
    CONF_UNIT_ID,
    DOMAIN,
    MODEL_DISPLAY,
    PLATFORMS,
)
from .coordinator import FastCoordinator, SlowCoordinator
from .entity import effective_name
from .models import get_profile

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a P5 relay from a config entry (Req 21.1, 21.2; design §10)."""
    host: str = entry.data[CONF_HOST]
    port: int = entry.data[CONF_PORT]
    unit_id: int = entry.data[CONF_UNIT_ID]
    model: str = entry.data[CONF_MODEL]

    # 1. Derive the capability profile (Req 3.1, 21.1).
    profile = get_profile(model)

    # 2. Create and connect the single shared Modbus client (design §4.1, Req 21.1).
    client = AsyncModbusTcpClient(host=host, port=port)
    await client.connect()

    # 3. Fast coordinator — created for every entry (Req 4.1, 21.1).
    fast = FastCoordinator(hass, client, unit_id, host, profile)

    # 4. Slow coordinator — only when the profile has analogue measurements
    #    (Req 4.2, 21.2). Scaling is initialised before the first poll (Req 20.1).
    slow: SlowCoordinator | None = None
    if profile.has_analogue:
        slow = SlowCoordinator(hass, client, unit_id, host, profile, fast)
        await slow.async_init_scaling()  # before any polling (Req 20.1, 21.2)

    # 5. First refresh populates initial data and the watchdog baseline before
    #    entities are added (Req 4.1, 5.1).
    await fast.async_config_entry_first_refresh()
    if slow is not None:
        await slow.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "client": client,
        "fast_coordinator": fast,
        "slow_coordinator": slow,
        "profile": profile,
    }

    # 6. Reload on options change so a rename takes effect (Req 18.4, 21.5).
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    # 7. Forward platforms (Req 21.1). The button platform creates entities only
    #    when cb_control is enabled (Req 14.2, 14.4).
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    _LOGGER.info(
        'P5 %s: loaded %s ("%s")',
        host,
        MODEL_DISPLAY[model],
        effective_name(entry),
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry and release Modbus resources (Req 21.3)."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        store = hass.data[DOMAIN].pop(entry.entry_id)
        # Close the shared TCP socket once, after platform unload (design §10).
        store["client"].close()
        _LOGGER.info('P5 %s: unloaded ("%s")', entry.data[CONF_HOST], effective_name(entry))
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry when options change (Req 18.4, 21.5)."""
    await hass.config_entries.async_reload(entry.entry_id)
