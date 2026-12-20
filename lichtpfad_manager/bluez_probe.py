"""BlueZ cache for Manager and optional standalone GATT inspection in the lab."""

import argparse
import asyncio
import json
import re

from dbus_fast import BusType, Message, MessageType
from dbus_fast.aio import MessageBus
from dbus_fast.errors import DBusError

import dfu


def bluez_lamps(objects, adapter, only=None):
    """Report only local cached observations, never bind them to a Mesh UUID."""
    services = {}
    for path, interfaces in objects.items():
        service = interfaces.get("org.bluez.GattService1")
        if service and path.startswith(adapter + "/"):
            services[path] = (
                service["Device"].value,
                service["UUID"].value.lower(),
                {},
            )
    for interfaces in objects.values():
        char = interfaces.get("org.bluez.GattCharacteristic1")
        if char and char["Service"].value in services:
            services[char["Service"].value][2][char["UUID"].value.lower()] = char[
                "Flags"
            ].value
    result = []
    for path, interfaces in objects.items():
        device = interfaces.get("org.bluez.Device1")
        if (
            (only is not None and only != path)
            or not device
            or not path.startswith(adapter + "/")
            or "ManufacturerData" not in device
        ):
            continue
        manufacturer = device["ManufacturerData"].value.get(1379)
        if not manufacturer:
            continue
        name = device["Name"].value if "Name" in device else ""
        info = dfu.advertisement(name, bytes(manufacturer.value))
        if not info:
            continue
        resolved = device.get("ServicesResolved")
        profile = (
            dfu.gatt_profile(
                [
                    (uuid, chars)
                    for owner, uuid, chars in services.values()
                    if owner == path
                ]
            )
            if resolved and resolved.value
            else "unknown"
        )
        result.append(info | {"gatt": profile, "suffix": device["Address"].value[-5:]})
    return result


async def managed_objects(bus):
    reply = await bus.call(
        Message(
            destination="org.bluez",
            path="/",
            interface="org.freedesktop.DBus.ObjectManager",
            member="GetManagedObjects",
        )
    )
    if reply.message_type != MessageType.METHOD_RETURN:
        raise OSError("BlueZ unavailable")
    return reply.body[0]


async def adapters():
    bus = MessageBus(bus_type=BusType.SYSTEM)
    try:
        await bus.connect()
        objects = await managed_objects(bus)
        result = []
        for path, interfaces in objects.items():
            props = interfaces.get("org.bluez.Adapter1")
            if props and re.fullmatch("/org/bluez/hci[0-9]+", path):
                result.append(
                    {
                        "address": props["Address"].value,
                        "name": props["Alias"].value,
                        "powered": props["Powered"].value,
                        "observations": bluez_lamps(objects, path),
                    }
                )
        return result
    finally:
        bus.disconnect()


async def local_adapters():
    try:
        return await asyncio.wait_for(adapters(), 3)
    except (OSError, EOFError, DBusError, KeyError):
        return []


async def link(bus, path, connect):
    reply = await bus.call(
        Message(
            destination="org.bluez",
            path=path,
            interface="org.bluez.Device1",
            member="Connect" if connect else "Disconnect",
        )
    )
    if reply.message_type != MessageType.METHOD_RETURN:
        raise OSError(reply.error_name or "BlueZ error")


def target(objects, adapter, path, address):
    device = objects[path]["org.bluez.Device1"]
    if device["Adapter"].value != adapter or device["Address"].value != address:
        raise ValueError("Adapter or address changed")
    observations = bluez_lamps(objects, adapter, path)
    if len(observations) != 1:
        raise ValueError("Missing or invalid Spot ONE SC advertisement")
    return device, observations[0]


async def inspect_device(bus, adapter, address, allow_connection):
    """CLI only. Never invoke a characteristic, pair or start a discovery session."""
    if not re.fullmatch("hci[0-9]+", adapter) or not re.fullmatch(
        r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address
    ):
        raise ValueError("Specify hciN and a full Bluetooth address")
    adapter = "/org/bluez/" + adapter
    path = adapter + "/dev_" + address.replace(":", "_")
    objects = await managed_objects(bus)
    if not objects[adapter]["org.bluez.Adapter1"]["Powered"].value:
        raise ValueError("Adapter powered off")
    device, initial = target(objects, adapter, path, address)
    if not allow_connection or device["Connected"].value:
        return initial
    opened = False
    try:
        await asyncio.wait_for(link(bus, path, True), 12)
        opened = True
        async with asyncio.timeout(10):
            while True:
                objects = await managed_objects(bus)
                device, observed = target(objects, adapter, path, address)
                if not device["Connected"].value:
                    raise ConnectionError("Device disconnected")
                if any(
                    initial[k] != observed[k]
                    for k in ("mode", "bootloader", "hardware", "hash_id", "firmware")
                ):
                    raise ValueError("Advertisement changed during probe")
                if device["ServicesResolved"].value:
                    return observed
                await asyncio.sleep(0.25)
    except TimeoutError:
        opened = True  # BlueZ may still be connecting on this dedicated lab adapter.
        raise
    finally:
        if opened:
            await asyncio.wait_for(link(bus, path, False), 5)


async def probe(args):
    bus = MessageBus(bus_type=BusType.SYSTEM)
    try:
        async with asyncio.timeout(35):
            await bus.connect()
            return await inspect_device(
                bus, args.adapter, args.address.upper(), args.connect_lab
            )
    finally:
        bus.disconnect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Inspect one previously discovered Spot ONE SC. Cache only by default."
    )
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--address", required=True)
    parser.add_argument(
        "--connect-lab",
        action="store_true",
        help="Temporarily connect on a dedicated test adapter for GATT discovery. No DFU commands.",
    )
    try:
        print(
            json.dumps(
                {
                    "install": False,
                    "observation": asyncio.run(probe(parser.parse_args())),
                }
            )
        )
    except (OSError, EOFError, DBusError, KeyError, ValueError) as error:
        parser.exit(1, f"Probe incomplete ({type(error).__name__}): {error}\n")
