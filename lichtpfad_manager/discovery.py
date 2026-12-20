"""Resolve HA-owned gateways. Keep delegated Digest credentials in memory only."""

import ipaddress
import json
import logging
import re
import time

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

DISCOVERY_ERRORS = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    WebSocketException,
)
SERVICE = "_esphomelib._tcp.local."
PRIVATE = tuple(
    ipaddress.ip_network(cidr)
    for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def private(host):
    try:
        return isinstance(host, str) and any(
            ipaddress.IPv4Address(host) in block for block in PRIVATE
        )
    except ValueError:
        return False


def loaded_macs(registry, entries):
    return {
        value.replace(":", "").lower()
        for device in registry
        if not device.get("disabled_by")
        and entries.intersection(device.get("config_entries", []))
        for kind, value in device.get("connections", [])
        if kind == "mac"
    }


def candidates(registry, records, entries):
    known = loaded_macs(registry, entries)
    for record in records:
        txt = record.get("properties") or {}
        mac = str(txt.get("mac", "")).replace(":", "").lower()
        name = record.get("name", "").removesuffix("." + SERVICE).replace("-", "_")
        if (
            record.get("type") == SERVICE
            and mac in known
            and re.fullmatch("[0-9a-f]{12}", mac)
            and txt.get("project_name") == "winnme.lichtpfad"
            # Zeroconf can still hold the initial announcement after pairing.
            # Only the firmware can confirm an active PSK and issue a credential.
            and any(
                str(txt.get(k, "")).startswith("Noise_")
                for k in ("api_encryption", "api_encryption_supported")
            )
            and re.fullmatch("[a-z0-9_]{1,63}", name)
            and isinstance(record.get("ip_addresses"), list)
        ):
            yield mac, name + "_lichtpfad_authorize", record["ip_addresses"]


def discover(token, bound=()):
    found, missing = _discover(token, bound)
    if missing:
        # Never retry an authorization. Recheck only missing advertisements
        # on a fresh socket, including ownership and loaded integration state.
        try:
            extra, _ = _discover(token, only=missing)
        except DISCOVERY_ERRORS:
            logging.getLogger(__name__).warning(
                "Home Assistant discovery retry unavailable"
            )
        else:
            found.update(extra)
    return found


def _discover(token, bound=(), only=None):
    with connect(
        "ws://supervisor/core/websocket",
        proxy=None,
        open_timeout=6,
        close_timeout=2,
        max_size=16 * 1024 * 1024,
    ) as ws:

        def receive(timeout=8):
            return json.loads(ws.recv(timeout=timeout))

        def send(**fields):
            ws.send(json.dumps(fields))

        if receive()["type"] != "auth_required":
            raise ValueError
        send(type="auth", access_token=token)
        if receive()["type"] != "auth_ok":
            raise ValueError
        records = {}

        def read_frame(deadline, collect=False):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            frame = receive(remaining)
            if (
                collect
                and frame.get("type") == "event"
                and type(frame.get("id")) is int
                and frame["id"] == 3
            ):
                event = frame["event"]
                for record in event.get("add", []):
                    records[record["name"]] = record
                for record in event.get("remove", []):
                    records.pop(record["name"], None)
            return frame

        def result(seq, timeout=8):
            deadline = time.monotonic() + timeout
            while True:
                frame = read_frame(deadline, collect=seq in (3, 4))
                if (
                    frame.get("type") == "result"
                    and type(frame.get("id")) is int
                    and frame["id"] == seq
                ):
                    if frame.get("success") is not True:
                        if seq >= 5:
                            return {}
                        raise ValueError
                    return frame.get("result")

        send(id=1, type="config/device_registry/list")
        registry = result(1)
        send(id=2, type="config_entries/get", domain="esphome")
        entries = {
            entry["entry_id"]
            for entry in result(2)
            if entry["domain"] == "esphome" and entry["state"] == "loaded"
        }
        send(id=3, type="zeroconf/subscribe_discovery")
        result(3)
        deadline = time.monotonic() + 3
        try:
            while True:
                read_frame(deadline, collect=True)
        except TimeoutError:
            pass
        send(id=4, type="unsubscribe_events", subscription=3)
        result(4)
        found = {}
        missing = loaded_macs(registry, entries).intersection(bound)
        attempted = set()
        for seq, (mac, action, addresses) in enumerate(
            candidates(registry, records.values(), entries), 5
        ):
            if mac in attempted or (only is not None and mac not in only):
                continue
            missing.discard(mac)
            attempted.add(mac)
            send(
                id=seq,
                type="call_service",
                domain="esphome",
                service=action,
                service_data={"station": mac},
                return_response=True,
            )
            reply = result(seq, 15)
            response = reply.get("response") if isinstance(reply, dict) else None
            if not isinstance(response, dict):
                continue
            host = response.get("host")
            key = response.get("credential")
            if (
                private(host)
                and host in addresses
                and isinstance(key, str)
                and re.fullmatch("[a-f0-9]{64}", key)
            ):
                found[mac] = {
                    "host": host,
                    "username": "lp-manager",
                    "password": key,
                    "service": action.removesuffix("_authorize") + "_access",
                }
        return found, missing


def bindings(db):
    # Keep numeric slots stable while a device is offline. The original network
    # key is also used by archive, profile, journal and transaction lookups.
    db.execute(
        "CREATE TABLE IF NOT EXISTS ha_gateways(mac TEXT PRIMARY KEY,net TEXT UNIQUE)"
    )
    return dict(db.execute("SELECT mac,net FROM ha_gateways ORDER BY rowid"))


def merge(db, manual, found):
    known = bindings(db)
    db.execute(
        "CREATE TABLE IF NOT EXISTS ha_services(mac TEXT PRIMARY KEY,service TEXT)"
    )
    db.executemany(
        "INSERT OR REPLACE INTO ha_services VALUES(?,?)",
        [(mac, item["service"]) for mac, item in found.items() if "service" in item],
    )
    services = dict(db.execute("SELECT mac,service FROM ha_services"))
    entries = [item.copy() for item in manual]
    indices = {
        json.dumps([g["project"], g["network"], g["host"]]): i
        for i, g in enumerate(entries)
    }
    for mac, item in sorted(found.items()):
        if mac in known:
            continue
        matching = [
            net for net, i in indices.items() if entries[i]["host"] == item["host"]
        ]
        if len(matching) > 1:
            continue
        net = (
            matching[0]
            if matching
            else json.dumps(["Home Assistant", "Lichtpfad " + mac, mac])
        )
        if net in known.values():
            continue
        db.execute("INSERT INTO ha_gateways VALUES(?,?)", (mac, net))
        known[mac] = net
    for mac, net in known.items():
        if mac in services and mac not in found and net in indices:
            entries[indices[net]]["service"] = services[mac]
        if net in indices:
            if mac in found:
                entries[indices[net]].update(found[mac], net=net)
            continue
        project, network, _ = json.loads(net)
        entries.append(
            dict(
                project=project,
                network=network,
                net=net,
                **found.get(mac, {"host": "", "service": services.get(mac)}),
            )
        )
    return entries


def access(token, service, enabled):
    if not re.fullmatch("[a-z0-9_]{1,63}_lichtpfad_access", service):
        raise ValueError
    with connect(
        "ws://supervisor/core/websocket", proxy=None, open_timeout=6, close_timeout=2
    ) as ws:
        if json.loads(ws.recv(timeout=8))["type"] != "auth_required":
            raise ValueError
        ws.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(ws.recv(timeout=8))["type"] != "auth_ok":
            raise ValueError
        ws.send(
            json.dumps(
                {
                    "id": 1,
                    "type": "call_service",
                    "domain": "esphome",
                    "service": service,
                    "service_data": {"enabled": enabled},
                }
            )
        )
        result = json.loads(ws.recv(timeout=15))
        if result.get("id") != 1 or not result.get("success"):
            raise ValueError
