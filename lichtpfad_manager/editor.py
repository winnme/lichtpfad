"""Build a key-free editor and apply reviewed changes to a private backup copy."""

import hashlib
import json
import re
from uuid import uuid4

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


CLOCK = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]")
EXTRA = {
    LIGHT: {
        "mainLightImpulse": bool,
        "mainLightBacklight": bool,
        "dimModeDynamic": bool,
        "softStart": 16777,
        "softEnd": 16777,
    },
    BRIGHT: {
        "operationTime": bool,
        "startOperationTime": str,
        "endOperationTime": str,
        "savingMode": bool,
        "startSavingMode": str,
        "endSavingMode": str,
        "dimThresholdMaxLuxLevel": 167772,
        "dimMinLightLevel": 100,
        "dimMaxLightLevel": 100,
        "minLightLevel": 100,
        "maxLightLevel": 100,
        "disableOnLightLevel": bool,
        "regulatorAccuracy": 100,
        "constantLightingControlHysteresis": 100,
    },
    "neighborSettings": {"neighborLevel": 100, "neighborBacklight": bool},
}


def advanced(vendor, common, pid, index):
    for table, keys in EXTRA.items():
        matches = [r for r in vendor.get(table, []) if r.get("profileId") == pid]
        if len(matches) != 1:
            continue
        row = matches[0]
        for key, bound in keys.items():
            value = row.get(key)
            if bound is bool and type(value) is bool:
                spec = {"options": [False, True]}
            elif bound is str and isinstance(value, str) and CLOCK.fullmatch(value):
                spec = {"clock": True}
            elif type(bound) is int and type(value) is int and 0 <= value <= bound:
                spec = {"maximum": bound}
            else:
                continue
            yield (
                {**common, **spec, "field": key, "value": value, "advanced": index},
                row,
                key,
            )


def validate_setting(row, key):
    for low, high in (
        ("dimMinLightLevel", "dimMaxLightLevel"),
        ("minLightLevel", "maxLightLevel"),
    ):
        if key in (low, high) and low in row and high in row:
            require(row[low] <= row[high])
    for enabled, suffix in (
        ("operationTime", "OperationTime"),
        ("savingMode", "SavingMode"),
    ):
        start, end = "start" + suffix, "end" + suffix
        if key in (enabled, start, end) and row.get(enabled):
            require(
                all(CLOCK.fullmatch(row[k]) for k in (start, end))
                and row[start] != row[end]
            )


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
    extra = []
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
        extra.append(advanced(vendor, common, row["id"], len(extra)))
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

    # Keep the original field positions stable for existing draft files.
    for fields_for_profile in extra:
        yield from fields_for_profile

    groups = steinel.indexed(vendor.get("groupInfos", []), "groupAddress")
    edges = {(r["source"], r["target"]) for r in view["neighbors"]}
    for origin, info in groups.items():
        key = "brightnessIndependentNeighborGroupFunction"
        if type(info.get(key)) is bool:
            yield (
                {
                    "kind": "group",
                    "field": "independent",
                    "label": f"{origin:04X}",
                    "options": [True, False],
                    "value": info[key],
                },
                info,
                key,
            )
        if not (
            0xC000 <= origin <= 0xFEFF and info.get("networkUuid") == data["meshUUID"]
        ):
            continue
        for target, other in groups.items():
            if (
                origin == target
                or not 0xC000 <= target <= 0xFEFF
                or other.get("networkUuid") != data["meshUUID"]
            ):
                continue
            edge = (origin, target)
            # Bound the matrix for large imports while keeping existing edges editable.
            if len(groups) > 32 and edge not in edges:
                continue
            yield (
                {
                    "kind": "group",
                    "field": "neighbor",
                    "label": f"{origin:04X} → {target:04X}",
                    "targets": [origin, target],
                    "options": [True, False],
                    "value": edge in edges,
                },
                vendor,
                edge,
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
        elif field.get("clock"):
            require(isinstance(new, str) and CLOCK.fullmatch(new))
        elif field["field"] == "name":
            require(
                isinstance(new, str)
                and new == new.strip()
                and new.isprintable()
                and 0 < len(new.encode()) <= 64
            )
        else:
            require(type(new) is int and 0 <= new <= field["maximum"])
        if field["field"] == "neighbor":
            rows = target.setdefault("neighbors", [])
            origin, destination = key
            if new:
                rows.append(
                    {
                        "id": str(uuid4()),
                        "networkUuid": data["meshUUID"],
                        "groupAddress": origin,
                        "neighborAddress": destination,
                    }
                )
            else:
                rows[:] = [
                    row
                    for row in rows
                    if (row["groupAddress"], row["neighborAddress"]) != key
                ]
        elif target is None:
            steinel.change_leader(data, new)
        else:
            target[key] = new
    for index in seen:
        field, target, key = catalog[index]
        if "advanced" in field:
            validate_setting(target, key)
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
    draft = lpcfg.encode(
        result, password, revision + 1, lpcfg.preserve_original(raw, extensions)
    )
    require(lpcfg.decode(draft, password)[0] == result)
    with gateway_config.LOCK:
        gateway_config.keep(directory, original)
        gateway_config.keep(directory, draft)
    return draft


def differences(base_raw, latest_raw):
    """Report changed editable fields and counts only for opaque manufacturer data."""
    if base_raw == latest_raw:
        return None
    original = steinel.parse(base_raw)
    current = steinel.parse(latest_raw)
    require(original["meshUUID"] == current["meshUUID"])

    def count(left, right):
        if type(left) is not type(right):
            return 1
        if isinstance(left, dict):
            return len(left.keys() ^ right.keys()) + sum(
                count(left[k], right[k]) for k in left.keys() & right.keys()
            )
        if isinstance(left, list):
            return abs(len(left) - len(right)) + sum(
                count(a, b) for a, b in zip(left, right, strict=False)
            )
        return int(left != right)

    old = [f for f, _, _ in fields(original)]
    new = [f for f, _, _ in fields(current)]
    changes = []
    if len(old) == len(new):
        for a, b in zip(old, new, strict=True):
            if any(
                a.get(k) != b.get(k)
                for k in ("kind", "field", "targets", "scene", "advanced")
            ):
                return {"count": count(original, current), "fields": []}
            if not same(a["value"], b["value"]):
                changes.append({"field": a, "after": b["value"]})
    return {"count": count(original, current), "fields": changes}
