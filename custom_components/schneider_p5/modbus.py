"""Thin async Modbus helpers and decoders (design §4.1).

All addresses passed to :func:`read_holding` and :func:`write_register` are
*wire* addresses (register number − 1, comms reference §1). Use
:func:`custom_components.schneider_p5.const.wire` to convert documented register
numbers before calling these helpers.

A per-client :class:`asyncio.Lock` serialises transactions so a fast (1 s) and a
slow (30 s) poll never interleave frames on the same shared TCP socket
(design §4.1).
"""

from __future__ import annotations

import asyncio
import struct
from typing import Final

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ConnectionException, ModbusException

from .const import CB_WRITE_VALUE, REG_CB_EXECUTE, SBO_SELECT_DELAY_S, wire

# A single lock per client instance, keyed by object id. The client is shared by
# both coordinators of one config entry (design §4.1).
_CLIENT_LOCKS: Final[dict[int, asyncio.Lock]] = {}


def _client_lock(client: AsyncModbusTcpClient) -> asyncio.Lock:
    """Return the transaction lock associated with a client instance."""
    return _CLIENT_LOCKS.setdefault(id(client), asyncio.Lock())


async def read_holding(
    client: AsyncModbusTcpClient,
    start_wire_addr: int,
    count: int,
    unit_id: int,
) -> list[int] | None:
    """Read ``count`` holding registers (FC03) starting at a wire address.

    Returns the list of UInt16 register words, or ``None`` on any connection or
    Modbus error (design §4.1). Callers treat ``None`` as a failed batch and
    raise ``UpdateFailed`` (Req 4.11, 17.1).

    The pymodbus 3.x API takes the wire address positionally and the unit/slave
    via the ``device_id=`` keyword (renamed from ``slave=`` in pymodbus 3.10;
    HA ships 3.11).
    """
    try:
        async with _client_lock(client):
            result = await client.read_holding_registers(
                start_wire_addr, count=count, device_id=unit_id
            )
    except (ConnectionException, ModbusException):
        return None
    except Exception:  # noqa: BLE001 - surface as a failed batch, never crash the loop
        return None
    if result is None or result.isError():
        return None
    return list(result.registers)


def _check_write_result(result: object, wire_addr: int, unit_id: int) -> None:
    """Raise ``ModbusException`` if an FC06 write response is missing or an error.

    A relay can signal rejection two ways: by *raising* a ``ModbusException``
    (transport-level failure, raised by the pymodbus call itself) or by
    *returning* a response whose ``isError()`` is True (a Modbus exception
    response, FC error 01–07). This helper handles the latter so a write can
    never appear to succeed when the relay rejected it (design §4.5,
    Req 15.3, 16.3). It performs no I/O and acquires no lock, so it can be used
    inside an already-held transaction lock.
    """
    if result is None:
        raise ModbusException(
            f"write_register got no response at wire addr {wire_addr} (unit {unit_id})"
        )
    if result.isError():
        # Relay returned a Modbus exception response (e.g. FC error 01–07);
        # the write was rejected even though no exception was raised.
        raise ModbusException(
            f"write_register rejected at wire addr {wire_addr} "
            f"(unit {unit_id}): {result}"
        )


async def write_register(
    client: AsyncModbusTcpClient,
    wire_addr: int,
    value: int,
    unit_id: int,
) -> None:
    """Write a single holding register (FC06) at a wire address.

    Acquires the per-client transaction lock for the single write and raises
    ``ModbusException`` on a missing or error response (see
    :func:`_check_write_result`). FC06 is mandatory for the execute registers
    (comms reference §6).
    """
    async with _client_lock(client):
        result = await client.write_register(wire_addr, value, device_id=unit_id)
    _check_write_result(result, wire_addr, unit_id)


async def cb_select_before_operate(
    client: AsyncModbusTcpClient,
    select_register: int,
    unit_id: int,
) -> None:
    """Perform a CB Select-Before-Operate sequence as one atomic transaction.

    Holds the per-client transaction lock for the entire sequence — select
    write → ``asyncio.sleep(SBO_SELECT_DELAY_S)`` → execute write — so no
    coordinator poll can interleave Modbus traffic between arming and firing the
    breaker operation (comms reference §6). This is the conservative choice for
    a live-switchgear output and keeps the post-operation logs ordered
    (select, execute, then the refresh poll).

    ``select_register`` is a documented register number; it is wire-adjusted
    internally via :func:`wire`, matching the addressing convention used by the
    callers of :func:`write_register`. The execute register
    (:data:`REG_CB_EXECUTE`) is fixed for Object 1.

    Each write is validated with the same missing/``isError()`` check as
    :func:`write_register`, so a rejected or unanswered *select* raises
    ``ModbusException`` before execute is attempted. The lock is always released
    in a ``finally`` block, so a failed or rejected write can never leave the
    shared client's lock held and wedge all polling.
    """
    select_wire = wire(select_register)
    execute_wire = wire(REG_CB_EXECUTE)
    lock = _client_lock(client)
    await lock.acquire()
    try:
        # Select (FC06). Validated before continuing, so a rejected select
        # aborts here and the execute write is never sent.
        result = await client.write_register(select_wire, CB_WRITE_VALUE, device_id=unit_id)
        _check_write_result(result, select_wire, unit_id)
        # Give the relay time to register the selection before execute, while
        # still holding the lock so no other traffic interleaves.
        await asyncio.sleep(SBO_SELECT_DELAY_S)
        # Execute (FC06, mandatory for the execute register).
        result = await client.write_register(execute_wire, CB_WRITE_VALUE, device_id=unit_id)
        _check_write_result(result, execute_wire, unit_id)
    finally:
        lock.release()


def decode_ieee754(high_word: int, low_word: int) -> float:
    """Decode two UInt16 words as a big-endian IEEE-754 float (comms reference §8).

    High word is at the lower register address. Worked example from the manual:
    0x3A83, 0x126F → 0.001.
    """
    return struct.unpack(">f", struct.pack(">HH", high_word, low_word))[0]


def to_int16(word: int) -> int:
    """Interpret a UInt16 register word as a signed Int16 (comms reference §10).

    Preserves sign for active/reactive power, power factor and cosφ so that
    import/export and leading/lagging are represented correctly.
    """
    return word - 0x10000 if word >= 0x8000 else word
