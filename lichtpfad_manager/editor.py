"""Build a key-free editor and apply reviewed changes to a private backup copy."""

import hashlib
import json

import gateway_config
import lpcfg
import steinel
from steinel import require

MAX_PATCH = 128 * 1024
LIGHT = "lightingSettings"
BRIGHT = "brightnessSettings"
SETTINGS = {
    "mode": (LIGHT, "operatingMode", ["FULL", "SEMI"]),
    "main": (LIGHT, "mainLightLevel", 100),
    "base": (LIGHT, "baseLightLevel", 100),
    "seconds": (LIGHT, "mainLightTime", 16777),
    "baseSeconds": (LIGHT, "baseLightTime", 16777),
    "lux": (BRIGHT, "minAmbientLuxLevel", 167772),
    "constant": (BRIGHT, "constantLightingControl", [False, True]),
}


def fields(data):
    """Yield the public descriptor and a private destination. Never accept JSON paths."""
    view = steinel.project(data)
    vendor = data["steinel"]
    names = {p["address"]: p["name"] for p in view["products"]}
    for kind, rows, key in [
        ("area", vendor.get("areas", []), "id"),
        ("device", data["nodes"], "unicastAddress"),
        ("scene", data.get("scenes", []), "number"),
    ]:
        for row in rows:
            if kind == "device" and steinel.address(row[key]) not in names:
                continue
            if isinstance(row.get("name"), str):
                yield (
                    {
                        "kind": kind,
                        "label": row["name"],
                        "field": "name",
                        "value": row["name"],
                    },
                    row,
                    "name",
                )
    for profile, row in zip(view["profiles"], vendor.get("profiles", []), strict=True):
        if row.get("protected") or not profile["addresses"]:
            continue
        targets = profile["addresses"]
        label = (
            profile["name"]
            + " · "
            + ", ".join(f"{names.get(a, '')} {a:04X}".strip() for a in targets)
        )
        affected = [
            p["address"]
            for p in view["products"]
            if p["address"] in targets or p["group"] in targets
        ]
        common = {
            "kind": "profile",
            "label": label,
            "targets": targets,
            "affected": affected,
            "scene": profile["scene"],
        }
        yield dict(**common, field="name", value=row["name"]), row, "name"
        for field, (section, key, limit) in SETTINGS.items():
            value = profile[field]
            if value is None:
                continue
            (dest,) = [s for s in vendor[section] if s.get("profileId") == row["id"]]
            if isinstance(limit, list):
                if not any(same(v, value) for v in limit):
                    continue
                bounds = {"options": limit}
            else:
                if type(value) is not int or not 0 <= value <= limit:
                    continue
                bounds = {"maximum": limit}
            yield dict(**common, field=field, value=value, **bounds), dest, key
    for role in view["functions"]:
        group = role["group"]
        members = {p["address"] for p in view["products"] if p["group"] == group}
        label = f"{group:04X}"
        leader = role["leader"]
        if leader is not None:
            options = [leader] + [
                s["element"]
                for s in view["sensors"]
                if s["node"] in members and s["kind"] == "lux" and not s["enabled"]
            ]
            choices = {
                s["element"]: names[s["node"]]
                for s in view["sensors"]
                if s["kind"] == "lux" and s["node"] in members
            }
            if len(options) > 1:
                yield (
                    {
                        "kind": "group",
                        "label": label,
                        "field": "leader",
                        "value": leader,
                        "options": options,
                        "choices": choices,
                    },
                    None,
                    None,
                )
        for sensor in vendor.get("occupancySensors", []):
            node = sensor["nodeAddress"]
            if node in members:
                element = sensor["elementAddress"]
                yield (
                    {
                        "kind": "group",
                        "label": f"{label} · {names[node]} {element:04X}",
                        "field": "motion",
                        "value": sensor["enabled"],
                        "options": [True, False],
                    },
                    sensor,
                    "enabled",
                )


def same(a, b):
    return type(a) is type(b) and a == b


def model(raw, revision):
    return {
        "source": hashlib.sha256(raw).hexdigest(),
        "revision": str(revision),
        "fields": [f for f, _, _ in fields(steinel.parse(raw))],
    }


def apply(raw, revision, patch):
    require(
        set(patch) == {"source", "revision", "changes"}
        and patch["source"] == hashlib.sha256(raw).hexdigest()
        and patch["revision"] == str(revision)
    )
    data = steinel.parse(raw)
    catalog = list(fields(data))
    changes = patch["changes"]
    require(type(changes) is list and 0 < len(changes) <= len(catalog))
    seen = set()
    for change in changes:
        require(set(change) == {"index", "before", "after"})
        index = change["index"]
        require(type(index) is int and 0 <= index < len(catalog) and index not in seen)
        seen.add(index)
        field, target, key = catalog[index]
        new = change["after"]
        require(
            same(change["before"], field["value"]) and not same(new, field["value"])
        )
        if "options" in field:
            require(any(same(new, v) for v in field["options"]))
        elif field["field"] == "name":
            require(
                isinstance(new, str)
                and new == new.strip()
                and new.isprintable()
                and 0 < len(new.encode()) <= 64
            )
        else:
            require(type(new) is int and 0 <= new <= field["maximum"])
        if target is None:
            steinel.change_leader(data, new)
        else:
            target[key] = new
    result = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    steinel.project(steinel.parse(result))
    return result


def revise(directory, password, payload):
    size = int.from_bytes(payload[:4], "little")
    require(0 < size <= MAX_PATCH and len(payload) > 4 + size)
    patch = json.loads(payload[4 : 4 + size], object_pairs_hook=steinel.unique)
    source = payload[4 + size :]
    require(len(source) <= lpcfg.LIMIT and 12 <= len(password) <= 512)
    protected = source.startswith(b"LPCF")
    raw, revision, extensions = (
        lpcfg.decode(source, password) if protected else (source, 1, [])
    )
    result = apply(raw, revision, patch)
    original = source if protected else lpcfg.encode(raw, password)
    draft = lpcfg.encode(result, password, revision + 1, extensions)
    require(lpcfg.decode(draft, password)[0] == result)
    with gateway_config.LOCK:
        gateway_config.keep(directory, original)
        gateway_config.keep(directory, draft)
    return draft
