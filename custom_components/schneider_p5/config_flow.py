"""Config and options flow for the PowerLogic P5 integration (design §7, §8; Req 1, 2, 18)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ConnectionException

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_CB_CONTROL,
    CONF_HOST,
    CONF_MODEL,
    CONF_NAME,
    CONF_PORT,
    CONF_UNIT_ID,
    DEFAULT_CB_CONTROL,
    DEFAULT_PORT,
    DEFAULT_UNIT_ID,
    DOMAIN,
    REG_ALIVE,
    RELAY_MODELS,
    UNIT_ID_MAX,
    UNIT_ID_MIN,
    wire,
)

_LOGGER = logging.getLogger(__name__)


def _user_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    """Build the connection form schema, retaining values on re-show (Req 1.1, 1.6)."""
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=d.get(CONF_NAME, "")): TextSelector(),
            vol.Required(CONF_MODEL, default=d.get(CONF_MODEL)): SelectSelector(
                SelectSelectorConfig(
                    options=RELAY_MODELS,
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key="model",
                )
            ),
            vol.Required(CONF_HOST, default=d.get(CONF_HOST, "")): TextSelector(),
            vol.Required(CONF_PORT, default=d.get(CONF_PORT, DEFAULT_PORT)): NumberSelector(
                NumberSelectorConfig(min=1, max=65535, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_UNIT_ID, default=d.get(CONF_UNIT_ID, DEFAULT_UNIT_ID)
            ): NumberSelector(
                NumberSelectorConfig(
                    min=UNIT_ID_MIN,
                    max=UNIT_ID_MAX,
                    step=1,
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_CB_CONTROL, default=d.get(CONF_CB_CONTROL, DEFAULT_CB_CONTROL)
            ): BooleanSelector(),
        }
    )


class P5ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the connection/model configuration flow (Req 1, 2)."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Single user step: form, validation, duplicate check, entry creation."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host: str = user_input[CONF_HOST]
            port = int(user_input[CONF_PORT])
            unit_id = int(user_input[CONF_UNIT_ID])

            error = await self._async_validate(host, port, unit_id)
            if error:
                errors["base"] = error
            else:
                # Step 3 — duplicate check (Req 2.5, 2.6).
                await self.async_set_unique_id(f"{host}:{port}:{unit_id}")
                self._abort_if_unique_id_configured()

                # Step 4 — entry creation (Req 1.9, 14.5).
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={
                        CONF_NAME: user_input[CONF_NAME],
                        CONF_MODEL: user_input[CONF_MODEL],
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_UNIT_ID: unit_id,
                        CONF_CB_CONTROL: user_input[CONF_CB_CONTROL],
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input),
            errors=errors,
        )

    async def _async_validate(self, host: str, port: int, unit_id: int) -> str | None:
        """Validate the connection; return an error key or None (Req 2.1–2.4; design §7 Step 2)."""
        if not (UNIT_ID_MIN <= unit_id <= UNIT_ID_MAX):
            return "invalid_unit_id"  # Req 1.6

        client = AsyncModbusTcpClient(host=host, port=port)
        try:
            if not await client.connect():
                return "cannot_connect"  # Req 2.2
            # Probe register 2001 (alive) as the "at least one register" read (Req 2.1).
            result = await client.read_holding_registers(
                wire(REG_ALIVE), count=1, device_id=unit_id
            )
            if result is None or result.isError():
                return "cannot_communicate"  # Req 2.1, 2.3
        except ConnectionException:
            return "cannot_connect"  # Req 2.2
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error validating P5 connection")
            return "unknown"  # Req 2.4
        finally:
            client.close()  # always close the test client
        return None

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler (Req 18)."""
        return P5OptionsFlowHandler(entry)


class P5OptionsFlowHandler(OptionsFlow):
    """Options flow exposing only the editable relay name (Req 18.1, 18.2)."""

    def __init__(self, entry: ConfigEntry) -> None:
        """Store the config entry being edited."""
        self.entry = entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the rename form and persist the new name to options (Req 18.3)."""
        if user_input is not None:
            return self.async_create_entry(title="", data={CONF_NAME: user_input[CONF_NAME]})

        # Pre-fill with the effective current name (Req 18.1).
        current = self.entry.options.get(CONF_NAME, self.entry.data[CONF_NAME])
        schema = vol.Schema({vol.Required(CONF_NAME, default=current): str})
        return self.async_show_form(step_id="init", data_schema=schema)
