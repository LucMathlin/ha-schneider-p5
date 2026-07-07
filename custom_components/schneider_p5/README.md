# Schneider Electric PowerLogic P5 — Home Assistant integration

A local-polling Home Assistant custom integration for Schneider Electric
PowerLogic P5 protection relays over Modbus TCP. Setup is model-driven: you pick
the relay model and the integration creates exactly the sensors, binary sensors,
and (optionally) the breaker-control buttons that model provides.

- **IoT class:** `local_polling`
- **Connection:** Modbus TCP (FC03 read, FC06 write)
- **Polling:** fixed 1 s for status/diagnostics, fixed 30 s for analogue measurements
- **Dependency:** `pymodbus==3.6.9`

## Supported models

`P5U20-CT`, `P5U20-LPCT/LPVT`, `P5V20`, `P5F30`, `P5M30`, `P5T30`, `P5L30`.

The selected model determines which measurements and signals are created
(phase/neutral currents, phase/line/neutral voltages, frequency, power and
energy, 16 or 40 digital inputs, four switchgear object states, one or two
Ethernet link sensors, mode of use, and fault records).

## Installation

1. Copy the `schneider_p5` folder into your Home Assistant `custom_components`
   directory, so the path is:

   ```
   <config>/custom_components/schneider_p5/
   ```

2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration** and search for
   **Schneider Electric PowerLogic P5**.

(HACS users can add this repository as a custom repository of type
*Integration* instead of copying files manually.)

## Relay-side prerequisites

Configure the relay in eSetup Easergy Pro **before** adding the integration.
These come from the P5 Communication Manual (P5/EN C/02-503A §12); without them
the registers used here return errors and setup fails with `cannot_communicate`.

1. **Enable legacy points = On**
   Communication menu → Modbus slave main configuration. The integration uses
   the standard legacy point list (registers in the 2001–10034 range). With this
   off, every register returns an error or no data. This is the most common
   cause of a `cannot_communicate` setup failure.
2. **Via SCADA = Enabled**
   General Settings → Config Access. Required **only** for circuit-breaker
   control writes (Open/Close). Read-only monitoring works without it. When
   disabled, the relay rejects all control writes (read-only mode). Applies in
   Basic cybersecurity level.
3. **Ethernet Protocol = ModBusTCPs**
   Communication → Protocol configuration → Ethernet slot M. A relay **reboot**
   is required after activation.
4. **Static IP address** configured on the relay. DHCP is not used for Modbus
   TCP operation.
5. **Modbus slave address (Unit ID)** set to the value you will enter in the
   config flow (default 1, range 1–247).
6. *(Optional, topology-dependent)* **RSTP** enabled on both ports if you are
   daisy-chaining multiple relays.

## Configuration (config flow)

When you add the integration you are asked for:

| Field | Notes |
|---|---|
| **Name** | Display name for the relay and its device. |
| **Relay model** | Dropdown of the supported models; determines created entities. |
| **Host** | Hostname or IP of the relay or Modbus gateway. |
| **Modbus TCP port** | Default `502`. |
| **Unit ID** | Modbus slave address, `1`–`247`. Default `1`. |
| **Enable circuit breaker control** | Off by default. When on, Open CB / Close CB buttons are created. The relay's **Via SCADA** setting must also be enabled for commands to work. |

On submit the integration opens a Modbus TCP connection and reads the alive
register to verify communication. You will see:

- `cannot_connect` — TCP connection failed (check host, port, network).
- `cannot_communicate` — connected but the register read failed (enable legacy
  points and check the Unit ID).
- `invalid_unit_id` — Unit ID outside 1–247.
- `already_configured` — a relay with the same host, port, and Unit ID already
  exists.

After setup you can rename the relay from the integration's **Configure**
(options) dialog without removing and re-adding it.

### Circuit breaker control

When enabled, two buttons are created: **Open CB** and **Close CB**. Each press
performs the relay's Select-Before-Operate sequence on Object 1 (the breaker by
default): a select write followed by an execute write (FC06). Commands are
blocked while the relay is reported not alive. A failed write is logged at ERROR
and surfaced as an error in the UI, and a best-effort cancel is issued to clear
any pending selection.

## Hardware-verification items

Two behaviours follow the documented specification but should be confirmed
against a live relay. Both are marked in the source with `# HARDWARE-VERIFY:`
comments.

1. **Frequency scaling** (`coordinator.py`, frequency batch S7).
   Frequency is reported as `raw × freq_scale`, using the factor read from
   registers 10011–10012. The comms reference notes an ambiguity: raw `5000`
   with the default factor `0.1` yields `500`, not `50.0 Hz`. Confirm the read
   factor produces `50.0 Hz` from raw `5000`. If the relay returns `0.01` the
   formula is satisfied directly; if it returns `0.1`, an additional ÷10
   normalisation is required.

2. **P5U20-LPCT/LPVT line voltages** (`models.py`, design note N1).
   The comms reference lists this model among the line-voltage (VAB/VBC/VCA)
   models, but the normative requirements capability table shows line voltages
   as not present. The integration follows requirements.md: no line-voltage
   entities and registers 3214–3216 are not polled for this model. Confirm
   whether a physical P5U20-LPCT/LPVT actually exposes line voltages.

## Scope

Standard legacy point list (FC03 holding registers) and the Select-Before-Operate
CB control sequence only. The disturbance recorder, event-log readout, and
Modbus-master features are out of scope.
