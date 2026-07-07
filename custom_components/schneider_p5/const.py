"""Constants for the Schneider Electric PowerLogic P5 integration.

All register numbers below are documented (1-based) register numbers from the
P5 Communication Manual (P5/EN C/02-503A). The Modbus *wire* address sent on the
bus is always ``register number - 1`` (comms reference §1). Use
:func:`wire` to convert a documented register number to its wire address; do not
scatter raw ``- 1`` arithmetic across the codebase (design §4.1, Property 10).
"""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "schneider_p5"

# Platforms forwarded on setup (design §10).
PLATFORMS: Final[list[str]] = ["sensor", "binary_sensor", "button"]

# ---------------------------------------------------------------------------
# Wire-address convention (comms reference §1, design §4.1, Property 10)
# ---------------------------------------------------------------------------

# The single offset between a documented register number and its Modbus wire
# address. Defined once here and used everywhere via ``wire()``.
REGISTER_WIRE_OFFSET: Final = 1


def wire(register: int) -> int:
    """Return the Modbus wire address for a documented register number.

    The relay's frame address is always the register number minus one
    (comms reference §1). All read/write helpers receive wire addresses.
    """
    return register - REGISTER_WIRE_OFFSET


# ---------------------------------------------------------------------------
# Config-entry data keys (design §3.1)
# ---------------------------------------------------------------------------

CONF_NAME: Final = "name"
CONF_MODEL: Final = "model"
CONF_HOST: Final = "host"
CONF_PORT: Final = "port"
CONF_UNIT_ID: Final = "unit_id"
CONF_CB_CONTROL: Final = "cb_control"

DEFAULT_PORT: Final = 502
DEFAULT_UNIT_ID: Final = 1
DEFAULT_CB_CONTROL: Final = False

UNIT_ID_MIN: Final = 1
UNIT_ID_MAX: Final = 247

MANUFACTURER: Final = "Schneider Electric"

# ---------------------------------------------------------------------------
# Supported relay models (Req 1.2, design §3.1)
# ---------------------------------------------------------------------------

RELAY_MODELS: Final[list[str]] = [
    "P5U20-CT",
    "P5U20-LPCT/LPVT",
    "P5V20",
    "P5F30",
    "P5M30",
    "P5T30",
    "P5L30",
]

# Device-registry model display strings (Req 19.4).
MODEL_DISPLAY: Final[dict[str, str]] = {
    "P5U20-CT": "PowerLogic P5U20-CT",
    "P5U20-LPCT/LPVT": "PowerLogic P5U20-LPCT/LPVT",
    "P5V20": "PowerLogic P5V20",
    "P5F30": "PowerLogic P5F30",
    "P5M30": "PowerLogic P5M30",
    "P5T30": "PowerLogic P5T30",
    "P5L30": "PowerLogic P5L30",
}

# ---------------------------------------------------------------------------
# Fast-cadence registers (1 s, design §4.2, comms reference §9)
# ---------------------------------------------------------------------------

REG_ALIVE: Final = 2001
REG_DI_LOW: Final = 2006  # DI1–DI16
REG_DI_HIGH: Final = 2007  # DI17–DI32
REG_DI_EXT: Final = 2008  # DI33–DI40 (low 8 bits; P5x30 only)
REG_OBJ1: Final = 2042
REG_OBJ2: Final = 2043
REG_OBJ3: Final = 2044
REG_OBJ4: Final = 2045
REG_MODE_OF_USE: Final = 2301
REG_REMOTE_LOCAL: Final = 2302
REG_ETH1_LINK: Final = 2303
REG_ETH2_LINK: Final = 2304
REG_FAULT_LAST: Final = 3410
REG_FAULT_I1: Final = 3411
REG_FAULT_IN1: Final = 3436

# ---------------------------------------------------------------------------
# Slow-cadence registers (30 s, design §4.2/§4.3, comms reference §10)
# ---------------------------------------------------------------------------

REG_IA: Final = 3015
REG_IB: Final = 3016
REG_IC: Final = 3017
REG_COSPHI: Final = 3058
REG_IN_CSH: Final = 3208  # IN.CSH residual / IN.meas
REG_IN_MEAS: Final = 3212  # IN.meas residual earth current
REG_IN_SENS: Final = 3213  # IN.sens sensitive earth current
REG_VAB: Final = 3214
REG_VBC: Final = 3215
REG_VCA: Final = 3216
REG_VA: Final = 3217
REG_VB: Final = 3218
REG_VC: Final = 3219
REG_VN: Final = 3220
REG_FREQUENCY: Final = 3221
REG_P_ACTIVE: Final = 3222
REG_Q_REACTIVE: Final = 3223
REG_S_APPARENT: Final = 3224
REG_POWER_FACTOR: Final = 3225
REG_EEXP_W0: Final = 3226
REG_EEXP_W1: Final = 3227
REG_EEXP_W2: Final = 3228
REG_EIMP_W0: Final = 3232
REG_EIMP_W1: Final = 3233
REG_EIMP_W2: Final = 3234

# ---------------------------------------------------------------------------
# Scaling registers (read once at init, design §4.4, comms reference §8)
# These are the only four groups read (Req 20.1; resolution N2 forbids IN scaling).
# ---------------------------------------------------------------------------

REG_POWER_SCALE: Final = 10001  # 10001–10002
REG_PF_SCALE: Final = 10003  # 10003–10004
REG_VOLT_SCALE: Final = 10007  # 10007–10008
REG_FREQ_SCALE: Final = 10011  # 10011–10012

DEFAULT_SCALE: Final = 1.0  # uniform fallback for all groups (Req 3.6, 20.5)

# Fixed (non-read) scaling divisors from the Req 3 register table (resolution N2).
IN_MEAS_DIVISOR: Final = 100  # 1.00 A = 100
IN_SENS_DIVISOR: Final = 1000  # 1.000 A = 1000
VN_DIVISOR: Final = 10  # 1.0 % Vn = 10
PF_DIVISOR: Final = 100  # 1.00 = 100 (applied before pf_scale)

# Energy reconstruction multipliers (base-10^4 three-word, comms reference §10).
ENERGY_W1_MULT: Final = 10_000
ENERGY_W2_MULT: Final = 100_000_000

# ---------------------------------------------------------------------------
# CB control registers — Object 1 (comms reference §6, design §4.5)
# Select-Before-Operate: write select, then execute (FC06 for execute).
# ---------------------------------------------------------------------------

REG_CB_OPEN_SELECT: Final = 2508  # Open select object 1
REG_CB_CLOSE_SELECT: Final = 2509  # Close select object 1
REG_CB_EXECUTE: Final = 2510  # Execute operation object 1 (FC06 only)
REG_CB_CANCEL: Final = 2516  # Cancel selected operation
CB_WRITE_VALUE: Final = 1

# Delay between the SBO select write and the execute write, so the relay
# registers the selection before execute is sent (comms reference §6).
SBO_SELECT_DELAY_S: Final = 0.2

# ---------------------------------------------------------------------------
# Enumerated value maps
# ---------------------------------------------------------------------------

# Mode of use (reg 2301, comms reference §9; Req 13.2).
MODE_MAP: Final[dict[int, str]] = {
    0: "normal",
    1: "test",
    2: "test_block",
}
MODE_OPTIONS: Final[list[str]] = ["normal", "test", "test_block"]

# Object-state position map (regs 2042–2045; Req 12.3–12.5).
OBJECT_STATE_CLOSED: Final = 1
OBJECT_POSITION_MAP: Final[dict[int, str]] = {
    0: "open",
    1: "closed",
    2: "undefined",
}

# Link-up value for Ethernet link registers (regs 2303/2304).
LINK_UP: Final = 1

# Remote/Local state register value (reg 2302, comms reference §11).
# Remote=0, Local=1.
REMOTE_LOCAL_LOCAL: Final = 1

# Units of measurement not covered by HA constants.
UNIT_PERCENT_VN: Final = "% Vn"

# Apparent power unit. Req 10.5 / design §6.2 mandate kVA. Home Assistant's
# UnitOfApparentPower enum historically exposes only "VA", so the documented
# kVA value is provided as a literal here. CONFLICT FLAG: HA's "apparent_power"
# device class may only validate "VA"; requirements.md is normative and requires
# kVA, so kVA is used and this divergence is flagged rather than silently changed.
UNIT_KVA: Final = "kVA"

# Poll cadences (Req 4.3, 4.4) — fixed, not user-configurable.
FAST_INTERVAL_SECONDS: Final = 1
SLOW_INTERVAL_SECONDS: Final = 30

# Watchdog threshold: consecutive non-advancing alive reads before not-alive (Req 5.3).
WATCHDOG_STALL_THRESHOLD: Final = 3
