"""Inspect confirmed lighting settings or copy a compatible local profile."""

import argparse
import getpass
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
from network_snapshot import require
from release_guard import exclusive
from requests.auth import HTTPDigestAuth

FIELDS = {"threshold": (8, 16777200), "run_time": (16, 16777000)}
IDENTITY = ("company", "product", "composition_vid", "firmware", "hardware")


def current(node, field):
    bit, maximum = FIELDS[field]
    seen = node[field + "_seen_ms"]
    age = (node["uptime_ms"] - seen) & 0xFFFFFFFF
    value = node[field]
    if (
        node["functions"] & bit
        and seen
        and age < node["stale_after_ms"]
        and type(value) is int
        and 0 <= value <= maximum
    ):
        return value
    return None


def inspect_node(node):
    return {
        "address": node["address"],
        "verified": node["verified"],
        "available": node["available"],
        "functions": node["functions"],
        "elements": node["elements"],
        "capabilities": node["capabilities"],
        **{key: node[key] for key in IDENTITY},
        "settings": {field: current(node, field) for field in FIELDS},
    }


def profile(node):
    require(
        node["selected"]
        and node["available"]
        and node["verified"]
        and node["controls_allowed"]
        and not node["pending_controls"],
        "Device unavailable, unverified or busy",
    )
    require(
        node["company"] == 0x0563 and node["product"] and node["firmware"],
        "Incomplete identity",
    )
    values = {
        field: current(node, field)
        for field, (bit, _) in FIELDS.items()
        if node["functions"] & bit
    }
    require(
        values and all(v is not None for v in values.values()),
        "Wait for fresh confirmed settings",
    )
    return {
        "schema": 1,
        "identity": {key: node[key] for key in IDENTITY},
        "settings": values,
    }


def changes(desired, node):
    now = profile(node)
    require(
        desired["schema"] == 1 and desired["identity"] == now["identity"],
        "Model or revision mismatch",
    )
    values = desired["settings"]
    require(
        isinstance(values, dict) and values and values.keys() <= now["settings"].keys(),
        "Unsupported settings",
    )
    for field, v in values.items():
        require(type(v) is int and 0 <= v <= FIELDS[field][1], "Out-of-range value")
    return {
        field: [now["settings"][field], v]
        for field, v in values.items()
        if v != now["settings"][field]
    }


def apply_profile(desired, read, send, save_path):
    before = read()
    diff = changes(desired, before)
    if not diff:
        return
    exclusive(save_path, json.dumps(profile(before)).encode())
    for field, (old, value) in diff.items():
        target = read()
        require(
            target["uuid"] == before["uuid"]
            and changes(desired, target).get(field) == [old, value],
            "Device or settings changed. Stop and review.",
        )
        seen = target[field + "_seen_ms"]
        send(field, value)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            time.sleep(1)
            target = read()
            require(
                target["uuid"] == before["uuid"]
                and target["verified"]
                and target["available"],
                "Device changed",
            )
            if (
                not target["pending_controls"]
                and target[field + "_seen_ms"] != seen
                and current(target, field) == value
            ):
                break
        else:
            raise TimeoutError("Write unconfirmed. Stop and inspect the device.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gateway")
    parser.add_argument("--address", type=lambda s: int(s, 0))
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--export", type=Path)
    action.add_argument("--compare", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--save-before", type=Path)
    args = parser.parse_args()
    require(
        not args.apply or (args.compare and args.save_before),
        "Applying requires --compare and --save-before",
    )
    require(not (args.export or args.compare) or args.address, "Choose one address")
    base = args.gateway.rstrip("/")
    url = urlsplit(base)
    require(
        url.scheme in ("http", "https")
        and url.hostname
        and not url.username
        and not url.path
        and not url.query
        and not url.fragment,
        "Gateway origin required",
    )
    with requests.Session() as session:
        session.trust_env = False
        session.auth = HTTPDigestAuth("admin", getpass.getpass("Gateway password: "))

        def nodes():
            r = session.get(base + "/api/nodes", timeout=10, allow_redirects=False)
            require(r.status_code == 200, "Gateway read failed")
            return [
                n
                for n in r.json()["nodes"]
                if n["selected"] and args.address in (None, n["address"])
            ]

        def read():
            items = nodes()
            require(
                len(items) == 1 and re.fullmatch("[0-9a-fA-F]{32}", items[0]["uuid"]),
                "Select one identified device",
            )
            return items[0]

        def send(field, value):
            r = session.post(
                base + "/steinel/node",
                data={"address": args.address, "command": field, "value": value},
                timeout=10,
                allow_redirects=False,
            )
            require(r.status_code == 200, "Command not accepted")

        if args.export:
            exclusive(args.export, json.dumps(profile(read()), indent=2).encode())
        elif args.compare:
            desired = json.loads(args.compare.read_text())
            print(json.dumps(changes(desired, read()), indent=2))
            if args.apply:
                apply_profile(desired, read, send, args.save_before)
        else:
            print(json.dumps([inspect_node(n) for n in nodes()], indent=2))


if __name__ == "__main__":
    main()
