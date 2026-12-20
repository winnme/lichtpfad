"""Read-only ESPHome registry comparison in a disposable Home Assistant Core."""

import asyncio
import hashlib
import ipaddress
import json
import os
import re
import tempfile
from pathlib import Path

from homeassistant import bootstrap
from homeassistant.helpers import entity_registry as er
from homeassistant.runner import RuntimeConfig


async def copy_stream(reader, writer):
    try:
        while chunk := await reader.read(16384):
            writer.write(chunk)
            await writer.drain()
    except ConnectionError:
        pass
    finally:
        writer.close()


async def inspect(folder, host, source, expected_mac, count):
    # Binding the outbound socket also works on multihomed WSL installations.
    async def relay(reader, writer):
        try:
            remote, sender = await asyncio.open_connection(
                host, 6053, local_addr=(source, 0) if source else None
            )
            await asyncio.gather(
                copy_stream(remote, writer), copy_stream(reader, sender)
            )
        finally:
            writer.close()

    async with await asyncio.start_server(relay, "127.0.0.1", 0) as listener:
        port = listener.sockets[0].getsockname()[1]
        hass = await bootstrap.async_setup_hass(
            RuntimeConfig(config_dir=folder, skip_pip=True, log_no_color=True)
        )
        if not hass or hass.config.recovery_mode:
            raise RuntimeError("Home Assistant startup failed")
        try:
            await hass.async_start()
            flow = await hass.config_entries.flow.async_init(
                "esphome",
                context={"source": "user"},
                data={"host": "127.0.0.1", "port": port},
            )
            if flow.get("step_id") == "confirm":
                flow = await hass.config_entries.flow.async_configure(
                    flow["flow_id"], {}
                )
            if flow["type"] != "create_entry":
                raise RuntimeError("ESPHome setup failed or requires credentials")
            entry = flow["result"]
            if entry.unique_id.replace(":", "").lower() != expected_mac:
                raise RuntimeError("Unexpected gateway identity")
            registry = er.async_get(hass)
            for _ in range(35):
                await asyncio.sleep(1)
                entities = er.async_entries_for_config_entry(registry, entry.entry_id)
                enabled = [e for e in entities if not e.disabled]
                if (
                    len(entities) == count
                    and enabled
                    and all(
                        (state := hass.states.get(e.entity_id))
                        and state.state != "unavailable"
                        for e in enabled
                    )
                ):
                    keys = sorted((e.unique_id, e.entity_id) for e in entities)
                    digest = hashlib.sha256(json.dumps(keys).encode()).hexdigest()
                    return digest, len(enabled)
            raise RuntimeError("Registry count or entity availability mismatch")
        finally:
            await hass.async_stop()


async def main():
    host = ipaddress.IPv4Address(os.environ["HA_TEST_HOST"])
    source = os.getenv("HA_TEST_SOURCE")
    mac = os.environ["HA_TEST_MAC"].replace(":", "").lower()
    count = int(os.environ["HA_TEST_COUNT"])
    path = Path(os.environ["HA_TEST_REGISTRY"])
    if (
        not host.is_private
        or host.is_multicast
        or host.is_unspecified
        or not re.fullmatch("[0-9a-f]{12}", mac)
        or count < 1
    ):
        raise ValueError("Check private gateway IP, station MAC and expected count")
    temporary = tempfile.TemporaryDirectory()
    folder = temporary.name
    try:
        Path(folder, "configuration.yaml").write_text(
            "homeassistant:\n  name: LocalTest\n  latitude: 0\n  longitude: 0\n  elevation: 0\n  time_zone: Europe/Berlin\n  unit_system: metric\nhttp:\n  server_host: 127.0.0.1\n  server_port: 18127\n"
        )
        digest, enabled = await inspect(folder, str(host), source, mac, count)
    finally:
        await asyncio.to_thread(temporary.cleanup)
    result = await asyncio.to_thread(compare, path, digest)
    print(f"HA registry {result}. {count} registered, {enabled} enabled and available.")


def compare(path, digest):
    if path.exists():
        if path.read_text() != digest:
            raise RuntimeError("Home Assistant entity identifiers changed")
        return "matched"
    else:
        with path.open("x") as stream:
            stream.write(digest)
        return "created"


if __name__ == "__main__":
    asyncio.run(main())
