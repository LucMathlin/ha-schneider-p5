"""Capability profiles for PowerLogic P5 relay models (design §3.2, Req 3).

The :class:`CapabilityProfile` is the single source of truth that decides which
entities are created and which registers are polled for a given relay model
(Req 3.2, 3.3, 3.4; Property 1). It is derived once at setup from
``config_entry.data["model"]`` and never mutated.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CapabilityProfile:
    """Immutable capability set implied by a selected relay model (Req 3.1)."""

    model: str  # echo of the selected Relay_Model (Req 3.1)
    phase_current: bool  # gates IA/IB/IC + reg 3015–3017 poll (Req 6)
    neutral_current: bool  # gates IN.meas/IN.sens + reg 3208/3212/3213 poll (Req 7)
    phase_voltage: bool  # gates VA/VB/VC + reg 3217–3219 poll (Req 8.1)
    line_voltage: bool  # gates VAB/VBC/VCA + reg 3214–3216 poll (Req 8.1)
    neutral_voltage: bool  # gates VN (% Vn) + reg 3220 poll (Req 8.2)
    frequency: bool  # gates frequency + reg 3221 poll; True only if phase_voltage (Req 9)
    power_energy: bool  # gates P/Q/S/PF/cosφ/energy; True only if phase_current AND phase_voltage (Req 10)
    digital_input_count: int  # number of DI binary sensors: 16 or 40 (Req 11.1, note N4)
    object_count: int  # always 4 switchgear object-state sensors (Req 12.1)
    ethernet_port_count: int  # Ethernet link sensors: 1 (P5x20) or 2 (P5x30) (Req 13.3)

    @property
    def has_analogue(self) -> bool:
        """Whether a Slow_Coordinator is required (Req 4.2, 21.2)."""
        return (
            self.phase_current
            or self.neutral_current
            or self.phase_voltage
            or self.line_voltage
            or self.neutral_voltage
            or self.frequency
            or self.power_energy
        )


# Model → profile mapping (design §3.2 table, Req 3).
#
# NOTE: design §3.2's summary table lists digital_input_count = 32 for P5x30
# models, but that contradicts design note N4, design §6.3, the build
# instructions, and Req 3 (hardware max 40, DI1–40 spread across registers
# 2006/2007/2008). Per the conflict rule (requirements.md is normative for
# behaviour), P5x30 models use 40 here. The "32" in the design summary table is
# treated as a transcription slip, not the intended count.
MODEL_PROFILES: dict[str, CapabilityProfile] = {
    "p5u20_ct": CapabilityProfile(
        model="p5u20_ct",
        phase_current=True,
        neutral_current=True,
        phase_voltage=False,
        line_voltage=False,
        neutral_voltage=False,
        frequency=False,
        power_energy=False,
        digital_input_count=16,
        object_count=4,
        ethernet_port_count=1,
    ),
    "p5u20_lpct_lpvt": CapabilityProfile(
        model="p5u20_lpct_lpvt",
        phase_current=True,
        neutral_current=True,
        phase_voltage=True,
        # HARDWARE-VERIFY: design note N1 — the comms reference lists P5U20-LPCT
        # among the VAB/VBC/VCA models (3214–3216), but the Req 3 capability table
        # shows line voltages as "—" for this model. Following requirements.md
        # (normative): no line-voltage entities, 3214–3216 not polled. Confirm
        # against a live P5U20-LPCT/LPVT whether line voltages are in fact present.
        line_voltage=False,
        neutral_voltage=True,
        frequency=True,
        power_energy=True,
        digital_input_count=16,
        object_count=4,
        ethernet_port_count=1,
    ),
    "p5v20": CapabilityProfile(
        model="p5v20",
        phase_current=False,
        neutral_current=False,
        phase_voltage=True,
        line_voltage=True,
        neutral_voltage=True,
        frequency=True,
        # voltage-only relay: no currents → no power/energy (Req 10.2).
        power_energy=False,
        digital_input_count=16,
        object_count=4,
        ethernet_port_count=1,
    ),
    "p5f30": CapabilityProfile(
        model="p5f30",
        phase_current=True,
        neutral_current=True,
        phase_voltage=True,
        line_voltage=True,
        neutral_voltage=True,
        frequency=True,
        power_energy=True,
        digital_input_count=40,
        object_count=4,
        ethernet_port_count=2,
    ),
    "p5m30": CapabilityProfile(
        model="p5m30",
        phase_current=True,
        neutral_current=True,
        phase_voltage=True,
        line_voltage=True,
        neutral_voltage=True,
        frequency=True,
        power_energy=True,
        digital_input_count=40,
        object_count=4,
        ethernet_port_count=2,
    ),
    "p5t30": CapabilityProfile(
        model="p5t30",
        phase_current=True,
        neutral_current=True,
        # VN input only, no VA/VB/VC → no phase voltage, no frequency,
        # regs 3217–3219 and 3221 not polled (Req 8, 9.2).
        phase_voltage=False,
        line_voltage=False,
        neutral_voltage=True,
        frequency=False,
        power_energy=False,
        digital_input_count=40,
        object_count=4,
        ethernet_port_count=2,
    ),
    "p5l30": CapabilityProfile(
        model="p5l30",
        phase_current=True,
        neutral_current=True,
        phase_voltage=True,
        line_voltage=True,
        neutral_voltage=True,
        frequency=True,
        power_energy=True,
        digital_input_count=40,
        object_count=4,
        ethernet_port_count=2,
    ),
}


def get_profile(model: str) -> CapabilityProfile:
    """Look up the capability profile for a relay model (Req 3.1, Property 1)."""
    return MODEL_PROFILES[model]
