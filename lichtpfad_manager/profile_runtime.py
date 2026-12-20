"""Bounded key-free product projection shared with the offline ESP model."""

import struct
from uuid import UUID

import steinel
from steinel import require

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


def require_same_installation(before, after):
    """Allow profile edits, never implicit rekeying or node replacement."""
    require(UUID(before["meshUUID"]) == UUID(after["meshUUID"]))
    for field in ("appKeys", "netKeys"):
        require(
            steinel.indexed(before[field], "index")
            == steinel.indexed(after[field], "index")
        )

    def identities(data):
        result = {}
        for node in data["nodes"]:
            address = steinel.address(node["unicastAddress"])
            require(address not in result)
            result[address] = (
                node.get("UUID"),
                node.get("deviceKey"),
                len(node["elements"]),
            )
        return result

    require(identities(before) == identities(after))


def resolve(data):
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


def encode(blob, rows):
    plan = struct.pack("<4s24sB", b"LPR1", blob[8:32], len(rows))
    return plan + b"".join(
        PRODUCT.pack(uid, *values, *caps) for uid, values, _, caps in rows.values()
    )
