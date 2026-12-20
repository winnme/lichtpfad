"""Read-only, key-free area projection for a temporary live Manager session."""

import json
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from uuid import UUID

import editor
import lpcfg
import steinel


def reference(blob, password):
    raw, revision, _ = lpcfg.decode(blob, password)
    data = steinel.parse(raw)
    view = steinel.project(data)
    areas = steinel.indexed(view["areas"], "id")
    roles = steinel.indexed(view["functions"], "group")
    nodes = {steinel.address(n["unicastAddress"]): n for n in data["nodes"]}
    infos = steinel.indexed(data["steinel"]["nodeInfos"], "nodeAddress")
    identities = {}
    zones = []
    seen = set()
    for zone in view["zones"]:
        group = zone["group"]
        steinel.require(group not in seen and 0xC000 <= group <= 0xFEFF)
        seen.add(group)
        role = roles[group]
        members = []
        for product in view["products"]:
            if product["zone"] != zone["id"]:
                continue
            address = product["address"]
            uid = UUID(nodes[address]["UUID"])
            steinel.require(
                uid.int
                and uid.hex not in identities.values()
                and product["group"] == group
            )
            identities[str(address)] = uid.hex
            sensors = [
                s for s in view["sensors"] if s["node"] == address and s["enabled"]
            ]
            members.append(
                {
                    "address": address,
                    "name": product["name"],
                    "defaultScene": infos[address].get("defaultSceneNumber"),
                    "motion": [s["element"] for s in sensors if s["kind"] == "motion"],
                    "leader": next(
                        (
                            s["element"]
                            for s in sensors
                            if s["kind"] == "lux" and s["element"] == role["leader"]
                        ),
                        None,
                    ),
                }
            )
        steinel.require(
            sum(m["leader"] is not None for m in members)
            == int(role["leader"] is not None)
        )
        addresses = {group, *(p["address"] for p in members)}
        profiles = [
            {
                **{
                    k: p[k]
                    for k in (
                        "name",
                        "scene",
                        "mode",
                        "main",
                        "base",
                        "seconds",
                        "baseSeconds",
                        "lux",
                        "constant",
                    )
                },
                "address": a,
            }
            for p in view["profiles"]
            for a in p["addresses"]
            if a in addresses
        ]
        zones.append(
            {
                "name": areas[zone["area"]]["name"],
                "group": group,
                "members": members,
                "profiles": profiles,
                "defaultScene": role["defaultScene"],
                "motionGroups": role["motion"],
                "luxGroups": role["lux"],
                "controlGroups": role["control"],
            }
        )
    steinel.require(zones and identities)
    return {
        "network": UUID(data["meshUUID"]).hex,
        "revision": revision,
        "bytes": len(blob),
        "identities": identities,
        "zones": zones,
        "editor": editor.model(raw, revision),
        "scenes": view["scenes"],
    }


def match(plan, status, devices):
    if any(plan[k] != status.get(k) for k in ("network", "revision", "bytes")):
        return {"error": "archive"}
    try:
        by_address = steinel.indexed(devices, "address")
        for addr, uid in plan["identities"].items():
            node = by_address[int(addr)]
            if UUID(node["uuid"]).hex != uid or not node["selected"]:
                return {"error": "identity"}
    except (ValueError, TypeError, KeyError, AttributeError):
        return {"error": "identity"}
    return {k: plan[k] for k in ("revision", "zones", "editor", "scenes") if k in plan}


def install(stream, directory):
    size = int.from_bytes(stream.read(2), "little")
    steinel.require(12 <= size <= 512)
    password = stream.read(size)
    plan = reference(stream.read(lpcfg.LIMIT + 1), password)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False, mode="w") as out:
        json.dump(plan, out)
    os.replace(out.name, directory / "reference.json")


if __name__ == "__main__":
    if os.getenv("LICHTPFAD_LIVE_READONLY") != "1":
        raise SystemExit("Live mode required")
    try:
        install(sys.stdin.buffer, Path("/data"))
    except (
        ValueError,
        KeyError,
        AttributeError,
        IndexError,
        TypeError,
        OSError,
        EOFError,
        OverflowError,
        RecursionError,
        struct.error,
        zlib.error,
    ):
        raise SystemExit(
            "Cannot load this archive. Check the key and area assignments."
        ) from None
