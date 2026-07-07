"""Data update coordinators for the PowerLogic P5 integration (design §5).

Two fixed-cadence coordinators share one Modbus client per config entry:

* :class:`FastCoordinator` — 1 s; alive watchdog, digital inputs, object states,
  mode of use, Ethernet links, fault records (Req 4.1, 4.5).
* :class:`SlowCoordinator` — 30 s; analogue measurements with scaling applied
  (Req 4.2, 4.6, 20).

Each coordinator builds its batch plan once from the :class:`CapabilityProfile`
and re-issues the same plan every cycle (design §4.2).
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from pymodbus.client import AsyncModbusTcpClient

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DEFAULT_SCALE,
    ENERGY_W1_MULT,
    ENERGY_W2_MULT,
    FAST_INTERVAL_SECONDS,
    IN_MEAS_DIVISOR,
    IN_SENS_DIVISOR,
    PF_DIVISOR,
    REG_ALIVE,
    REG_COSPHI,
    REG_DI_LOW,
    REG_EEXP_W0,
    REG_EIMP_W0,
    REG_ETH1_LINK,
    REG_FAULT_IN1,
    REG_FAULT_LAST,
    REG_FREQ_SCALE,
    REG_FREQUENCY,
    REG_IA,
    REG_IN_CSH,
    REG_MODE_OF_USE,
    REG_OBJ1,
    REG_P_ACTIVE,
    REG_PF_SCALE,
    REG_POWER_SCALE,
    REG_VA,
    REG_VAB,
    REG_VN,
    REG_VOLT_SCALE,
    SLOW_INTERVAL_SECONDS,
    VN_DIVISOR,
    WATCHDOG_STALL_THRESHOLD,
    wire,
)
from .modbus import decode_ieee754, read_holding, to_int16
from .models import CapabilityProfile

_LOGGER = logging.getLogger(__name__)


class FastCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """1-second coordinator: status, diagnostics and the alive watchdog (design §5.1)."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: AsyncModbusTcpClient,
        unit_id: int,
        host: str,
        profile: CapabilityProfile,
    ) -> None:
        """Initialise the fast coordinator (Req 4.1, 4.3)."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"P5 Fast {host}",
            update_interval=timedelta(seconds=FAST_INTERVAL_SECONDS),
        )
        self.client = client
        self.unit_id = unit_id
        self.host = host
        self.profile = profile
        # Watchdog state (design §5.3).
        self._prev_alive: int | None = None
        self._stall_count: int = 0
        self.relay_alive: bool = True

    async def _async_update_data(self) -> dict[str, Any]:
        """Poll the fast batches and run the watchdog (Req 4.5, 5.1)."""
        # F1 — alive indicator, read first so the watchdog acts as early as
        # possible (design §4.2 batch F1, Req 5.1).
        b_alive = await read_holding(self.client, wire(REG_ALIVE), 1, self.unit_id)
        if b_alive is None:
            # Alive batch failed: do not advance the stall counter; mark the
            # whole cycle failed so all fast entities go unavailable (Req 17.1).
            raise UpdateFailed(f"P5 {self.host}: fast poll failed reading reg {REG_ALIVE}")

        # F2 — DI bitmask across three contiguous registers 2006/2007/2008.
        b_di = await read_holding(self.client, wire(REG_DI_LOW), 3, self.unit_id)
        # F3 — object states 1–4 (2042–2045).
        b_obj = await read_holding(self.client, wire(REG_OBJ1), 4, self.unit_id)
        # F4 — mode of use, remote/local state, Ethernet links (2301–2304).
        # Merged into one 4-register read: mode_of_use (2301), remote_local
        # (2302), eth1_link (2303), eth2_link (2304).
        b_mode_eth = await read_holding(self.client, wire(REG_MODE_OF_USE), 4, self.unit_id)
        # F6 — last fault + I>1 fault (3410/3411).
        b_fault = await read_holding(self.client, wire(REG_FAULT_LAST), 2, self.unit_id)
        # F7 — last fault IN>1 current (3436).
        b_fault_in = await read_holding(self.client, wire(REG_FAULT_IN1), 1, self.unit_id)

        if None in (b_di, b_obj, b_mode_eth, b_fault, b_fault_in):
            raise UpdateFailed(f"P5 {self.host}: fast poll failed reading a status batch")

        # The watchdog runs after a successful alive read and before the dict is
        # returned, so relay_alive and data update atomically for listeners
        # (design §5.1, §5.3).
        self._update_watchdog(b_alive[0])

        _LOGGER.debug("P5 %s: fast poll ok (6 batches)", self.host)
        return {
            "alive": b_alive[0],
            "di_low": b_di[0],  # DI1–DI16 (reg 2006)
            "di_high": b_di[1],  # DI17–DI32 (reg 2007)
            "di_ext": b_di[2],  # DI33–DI40 low 8 bits (reg 2008, P5x30)
            "obj1": b_obj[0],
            "obj2": b_obj[1],
            "obj3": b_obj[2],
            "obj4": b_obj[3],
            "mode_of_use": b_mode_eth[0],  # reg 2301
            "remote_local": b_mode_eth[1],  # reg 2302
            "eth1_link": b_mode_eth[2],  # reg 2303
            "eth2_link": b_mode_eth[3],  # reg 2304
            "fault_last": b_fault[0],  # raw (resolution N3, Req 13.4)
            "fault_i1": b_fault[1],  # raw
            "fault_in1": b_fault_in[0],  # raw
        }

    def _update_watchdog(self, alive: int) -> None:
        """Update ``relay_alive`` from the alive indicator (Req 5.2, 5.3; Property 4)."""
        if self._prev_alive is None:
            # First successful read establishes the baseline; treat as alive.
            self._prev_alive = alive
            self._stall_count = 0
            self.relay_alive = True
            return
        if alive != self._prev_alive:
            # Value advanced → relay is alive (Req 5.2).
            self._stall_count = 0
            if not self.relay_alive:
                _LOGGER.info("P5 %s: relay resumed (alive advancing)", self.host)  # Req 5.5
            self.relay_alive = True
        else:
            # Value unchanged this cycle.
            self._stall_count += 1
            if self._stall_count >= WATCHDOG_STALL_THRESHOLD and self.relay_alive:
                _LOGGER.warning("P5 %s: relay not alive (indicator stalled)", self.host)  # Req 5.3
                self.relay_alive = False
        self._prev_alive = alive


class SlowCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """30-second coordinator: analogue measurements with scaling (design §5.2)."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: AsyncModbusTcpClient,
        unit_id: int,
        host: str,
        profile: CapabilityProfile,
        fast: FastCoordinator,
    ) -> None:
        """Initialise the slow coordinator (Req 4.2, 4.4)."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"P5 Slow {host}",
            update_interval=timedelta(seconds=SLOW_INTERVAL_SECONDS),
        )
        self.client = client
        self.unit_id = unit_id
        self.host = host
        self.profile = profile
        self.fast = fast
        # Scaling factors initialised by async_init_scaling() before first poll
        # (design §4.4, Req 20.1). Default 1.0 everywhere (Req 3.6, 20.5).
        self.volt_scale: float = DEFAULT_SCALE
        self.power_scale: float = DEFAULT_SCALE
        self.freq_scale: float = DEFAULT_SCALE
        self.pf_scale: float = DEFAULT_SCALE

    async def async_init_scaling(self) -> None:
        """Read the in-profile scaling registers once before first poll (Req 20.1, 20.4)."""
        if self.profile.phase_voltage or self.profile.line_voltage:
            self.volt_scale = await self._read_scale(REG_VOLT_SCALE, "voltage")
        if self.profile.power_energy:
            self.power_scale = await self._read_scale(REG_POWER_SCALE, "power")
            self.pf_scale = await self._read_scale(REG_PF_SCALE, "power factor")
        if self.profile.frequency:
            self.freq_scale = await self._read_scale(REG_FREQ_SCALE, "frequency")

    async def _read_scale(self, register: int, group: str) -> float:
        """Read one scaling-register pair; fall back to 1.0 with a warning (Req 20.5)."""
        words = await read_holding(self.client, wire(register), 2, self.unit_id)
        if words is None:
            _LOGGER.warning(
                "P5 %s: scaling read failed for %s group; using %s",
                self.host,
                group,
                DEFAULT_SCALE,
            )
            return DEFAULT_SCALE
        return decode_ieee754(words[0], words[1])

    async def _async_update_data(self) -> dict[str, Any]:
        """Poll the in-profile analogue batches and apply scaling (Req 4.6, 4.9, 20.3)."""
        data: dict[str, Any] = {}
        p = self.profile

        # S1 — phase currents IA/IB/IC (3015–3017), 1 A = 1.
        if p.phase_current:
            words = await read_holding(self.client, wire(REG_IA), 3, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading regs 3015–3017")
            data["ia"], data["ib"], data["ic"] = (
                float(words[0]),
                float(words[1]),
                float(words[2]),
            )

        # S2 — cosφ (3058), Int16, raw/100 × pf_scale.
        if p.power_energy:
            words = await read_holding(self.client, wire(REG_COSPHI), 1, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading reg 3058")
            data["cosphi"] = (to_int16(words[0]) / PF_DIVISOR) * self.pf_scale

        # S3 — neutral currents. Read 3208–3213 in one call; decode only 3208
        # (IN.CSH/IN.meas), 3212 (IN.meas) and 3213 (IN.sens); discard the
        # duplicate phase currents 3209–3211 (design §4.2 S3, comms ref §10).
        if p.neutral_current:
            words = await read_holding(self.client, wire(REG_IN_CSH), 6, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading regs 3208–3213")
            in_csh = words[0] / IN_MEAS_DIVISOR  # reg 3208 (IN.CSH/IN.meas)
            in_meas = words[4] / IN_MEAS_DIVISOR  # reg 3212 (dedicated IN.meas)
            in_sens = words[5] / IN_SENS_DIVISOR  # reg 3213
            data["in_csh"] = in_csh
            # On CSH-input models the dedicated IN.meas register (3212) reads 0
            # and the value lives in 3208; fall back to in_csh in that case
            # (design §6.2 in_meas note).
            data["in_meas"] = in_meas if in_meas else in_csh
            data["in_sens"] = in_sens

        # S4 — line voltages VAB/VBC/VCA (3214–3216), raw × volt_scale.
        if p.line_voltage:
            words = await read_holding(self.client, wire(REG_VAB), 3, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading regs 3214–3216")
            data["vab"] = words[0] * self.volt_scale
            data["vbc"] = words[1] * self.volt_scale
            data["vca"] = words[2] * self.volt_scale

        # S5 — phase voltages VA/VB/VC (3217–3219), raw × volt_scale.
        if p.phase_voltage:
            words = await read_holding(self.client, wire(REG_VA), 3, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading regs 3217–3219")
            data["va"] = words[0] * self.volt_scale
            data["vb"] = words[1] * self.volt_scale
            data["vc"] = words[2] * self.volt_scale

        # S6 — VN residual voltage (3220), raw/10, unit "% Vn" (no read factor).
        if p.neutral_voltage:
            words = await read_holding(self.client, wire(REG_VN), 1, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading reg 3220")
            data["vn"] = words[0] / VN_DIVISOR

        # S7 — frequency (3221), raw × freq_scale.
        if p.frequency:
            words = await read_holding(self.client, wire(REG_FREQUENCY), 1, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading reg 3221")
            # HARDWARE-VERIFY: the frequency transform is ambiguous in the comms
            # reference §8 (raw 5000 × default 0.1 yields 500, not 50.0 Hz). This
            # applies the factor actually read from registers 10011–10012. Confirm
            # against a live relay that the read factor yields 50.0 Hz from raw
            # 5000; if the relay returns 0.1 an extra ÷10 normalisation is needed.
            # TODO: verify against live relay (design §4.3 frequency caveat).
            data["frequency"] = words[0] * self.freq_scale

        # S8 — P/Q/S/PF (3222–3225), power_scale / pf_scale; Int16 where signed.
        if p.power_energy:
            words = await read_holding(self.client, wire(REG_P_ACTIVE), 4, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading regs 3222–3225")
            data["p_active"] = to_int16(words[0]) * self.power_scale
            data["q_reactive"] = to_int16(words[1]) * self.power_scale
            data["s_apparent"] = words[2] * self.power_scale
            data["power_factor"] = (to_int16(words[3]) / PF_DIVISOR) * self.pf_scale

            # S9 — active energy export words 0/1/2 (3226–3228), base-10^4 reconstruction.
            words = await read_holding(self.client, wire(REG_EEXP_W0), 3, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading regs 3226–3228")
            data["eexp"] = (
                words[2] * ENERGY_W2_MULT + words[1] * ENERGY_W1_MULT + words[0]
            )

            # S10 — active energy import words 0/1/2 (3232–3234).
            words = await read_holding(self.client, wire(REG_EIMP_W0), 3, self.unit_id)
            if words is None:
                raise UpdateFailed(f"P5 {self.host}: slow poll failed reading regs 3232–3234")
            data["eimp"] = (
                words[2] * ENERGY_W2_MULT + words[1] * ENERGY_W1_MULT + words[0]
            )

        _LOGGER.debug("P5 %s: slow poll ok (%d keys)", self.host, len(data))
        return data
