"""Offline-only activation rehearsal. No gateway credentials or networking."""

import struct
import subprocess
import threading
from uuid import UUID

from fastapi import HTTPException

import gateway_config
import lpcfg
import steinel
from steinel import require

RUNNER = "/app/lpcfg-simulator"
LOCK = threading.Lock()
PRODUCT = struct.Struct("<16s6H4B2HI3B")
FIELDS = (
    "address",
    "group",
    "scene",
    "source",
    "leader",
    "motion",
    "mode",
    "main",
    "base",
    "constant",
    "seconds",
    "baseSeconds",
    "lux",
)


def resolve(raw):
    data = steinel.parse(raw)
    # Require the same area boundaries and physical assignments as the ESP preview.
    gateway_config.area_plan(data)
    view = steinel.project(data)
    nodes = steinel.indexed(
        [
            {"address": steinel.address(n["unicastAddress"]), "node": n}
            for n in data["nodes"]
        ],
        "address",
    )
    infos = steinel.indexed(data["steinel"]["nodeInfos"], "nodeAddress")
    functions = steinel.indexed(view["functions"], "group")
    rows = {}
    for product in view["products"]:
        address = product["address"]
        group = product["group"]
        require(product["zone"] and group in functions)
        role = functions[group]
        scene = infos[address].get("defaultSceneNumber")
        if scene is None:
            scene = role["defaultScene"]
        require(type(scene) is int and 0 < scene <= 65535)
        candidates = [p for p in view["profiles"] if p["scene"] == scene]
        # An explicit product profile owns all its fields. Never fill gaps
        # with values from an unrelated scene or a group override.
        specific = [p for p in candidates if address in p["addresses"]]
        (profile,) = specific or [p for p in candidates if group in p["addresses"]]
        motion = [
            s["element"]
            for s in view["sensors"]
            if s["kind"] == "motion" and s["node"] == address and s["enabled"]
        ]
        (motion_address,) = motion or [0]
        require(
            type(profile["constant"]) is bool and profile["mode"] in ("FULL", "SEMI")
        )
        for k, maximum in (
            ("main", 100),
            ("base", 100),
            ("seconds", 16777),
            ("baseSeconds", 16777),
            ("lux", 167772),
        ):
            require(type(profile[k]) is int and 0 <= profile[k] <= maximum)
        uid = UUID(nodes[address]["node"]["UUID"])
        require(uid.int and address not in rows)
        elements = nodes[address]["node"]["elements"]
        require(0 < len(elements) <= 8)
        masks = {"lux": 0, "motion": 0}
        for sensor in view["sensors"]:
            if sensor["node"] != address:
                continue
            offset = sensor["element"] - address
            require(
                any(m["modelId"].upper() == "1100" for m in elements[offset]["models"])
            )
            masks[sensor["kind"]] |= 1 << offset
        values = (
            address,
            group,
            scene,
            address if specific else group,
            role["leader"] or 0,
            motion_address,
            int(profile["mode"] == "SEMI"),
            profile["main"],
            profile["base"],
            int(profile["constant"]),
            profile["seconds"],
            profile["baseSeconds"],
            profile["lux"],
        )
        rows[address] = (
            uid.bytes,
            values,
            product["name"],
            (len(elements), masks["lux"], masks["motion"]),
        )
    require(0 < len(rows) <= 16)
    return rows


def frame(body):
    return struct.pack("<I", len(body)) + body


def image(blob, rows):
    plan = struct.pack("<4s24sB", b"LPR1", blob[8:32], len(rows))
    return frame(blob) + frame(
        plan
        + b"".join(
            PRODUCT.pack(uid, *values, *caps) for uid, values, _, caps in rows.values()
        )
    )


def rehearse(blob, password):
    if not LOCK.acquire(blocking=False):
        raise HTTPException(409, "Rehearsal busy")
    try:
        raw, rev, extensions = lpcfg.decode(blob, password)
        original = lpcfg.original(raw, extensions)
        require(original != raw and 1 < rev < 2**64 - 1)
        before_data, after_data = steinel.parse(original), steinel.parse(raw)
        for key in ("appKeys", "netKeys"):
            require(before_data[key] == after_data[key])

        def credentials(data):
            return {
                steinel.address(n["unicastAddress"]): (
                    n.get("UUID"),
                    n.get("deviceKey"),
                )
                for n in data["nodes"]
            }

        require(credentials(before_data) == credentials(after_data))
        old = resolve(original)
        new = resolve(raw)
        require(old.keys() == new.keys() and all(old[a][0] == new[a][0] for a in old))
        # Reconstruct a baseline from the embedded source. The rollback is
        # a new revision and does not reset a sequence or any sender state.
        base = lpcfg.encode(original, password, 1)
        restored = lpcfg.encode(original, password, rev + 1)
        check, revision, _ = lpcfg.decode(restored, password)
        require(check == original and revision == rev + 1)
        payload = image(base, old) + image(blob, new) + image(restored, old)
        try:
            result = subprocess.run(
                [RUNNER], input=payload, stdout=subprocess.PIPE, timeout=10, check=True
            )
        except (subprocess.SubprocessError, OSError):
            raise HTTPException(422, "Simulated activation failed") from None
        lines = result.stdout.splitlines()
        require(len(lines) == len(new))
        products = []
        for (addr, (_, expected, name, _)), line in zip(
            new.items(), lines, strict=True
        ):
            *values, mask = map(int, line.split())
            actual = tuple(values)
            previous = old[addr][1]
            confirmed = [
                k
                for k in ("lux", "seconds")
                if previous[FIELDS.index(k)] != expected[FIELDS.index(k)]
            ]
            require(mask == int("lux" in confirmed) + 2 * int("seconds" in confirmed))
            require(actual == expected)
            products.append(
                {
                    "name": name,
                    "confirmed": confirmed,
                    "before": dict(zip(FIELDS, old[addr][1], strict=True)),
                    "active": dict(zip(FIELDS, actual, strict=True)),
                }
            )
        return {"revision": str(rev), "restored": str(rev + 1), "products": products}
    finally:
        LOCK.release()
