# Schneider Electric PowerLogic P5

[![Validate](https://github.com/LucMathlin/ha-schneider-p5/actions/workflows/validate.yml/badge.svg)](https://github.com/LucMathlin/ha-schneider-p5/actions/workflows/validate.yml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

[![Add to HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=LucMathlin&repository=ha-schneider-p5&category=integration)

A Home Assistant custom integration for Schneider Electric PowerLogic P5 power meters via Modbus TCP.

## Supported Devices

- Schneider Electric PowerLogic P5 series

## Features

- Real-time power monitoring (voltage, current, active/reactive/apparent power, energy)
- Power quality metrics (power factor, frequency, THD)
- Per-phase and total readings
- Binary sensors for alarm/fault states
- Button entities for meter operations
- Diagnostics download support
- Configurable via the Home Assistant UI (config flow)

## Installation

### HACS (Recommended)

1. Open HACS in Home Assistant
2. Click the three dots menu → **Custom repositories**
3. Add `https://github.com/LucMathlin/ha-schneider-p5` with category **Integration**
4. Search for "Schneider Electric PowerLogic P5" and install
5. Restart Home Assistant

### Manual

1. Copy `custom_components/schneider_p5/` to your Home Assistant `config/custom_components/` directory
2. Restart Home Assistant

## Configuration

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for "Schneider Electric PowerLogic P5"
3. Enter the Modbus TCP host, port, and slave ID
4. Configure polling interval as needed

## Requirements

- Modbus TCP connectivity to the P5 meter
- `pymodbus>=3.6,<4.0` (installed automatically)
