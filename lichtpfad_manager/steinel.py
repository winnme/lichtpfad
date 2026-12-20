"""Steinel backup projection. Keep the original bytes separately for restoration."""

import json
import math
from uuid import UUID


def require(condition):
    if not condition:
        raise ValueError("Invalid network backup")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def numeric(value):
    number = float(value)
    require(math.isfinite(number))
    return number


def parse(raw):
    data = json.loads(
        raw.decode("utf-8-sig"),
        object_pairs_hook=unique,
        parse_float=numeric,
        parse_constant=numeric,
    )
    require(isinstance(data, dict) and not data.get("partial"))
    UUID(data["meshUUID"])
    require(data["nodes"] and data["netKeys"] and data["appKeys"])
    return data


def indexed(rows, field):
    result = {}
    for row in rows:
        key = row[field]
        require(key is not None and key not in result)
        result[key] = row
    return result


def address(value):
    n = int(value, 16) if isinstance(value, str) else value
    require(type(n) is int and 0 < n <= 65535)
    return n


def program_records(vendor, groups, profiles, infos):
    neighbors = []
    edges = set()
    for row in vendor.get("neighbors", []):
        source, target = row["groupAddress"], row["neighborAddress"]
        require(
            source in groups
            and target in groups
            and source != target
            and (source, target) not in edges
        )
        edges.add((source, target))
        neighbors.append({"source": source, "target": target})
    reactions = []
    windows = []
    for row in vendor.get("neighborSettings", []):
        pid = row.get("profileId")
        if pid is not None:
            require(pid in profiles)
            reactions.append(
                {
                    "profile": pid,
                    "level": row["neighborLevel"],
                    "backlight": row["neighborBacklight"],
                }
            )
    for row in vendor.get("brightnessSettings", []):
        pid = row.get("profileId")
        if pid is None:
            continue
        require(pid in profiles)
        for key, suffix in (
            ("operationTime", "OperationTime"),
            ("savingMode", "SavingMode"),
        ):
            if key not in row:
                continue
            start, end = row.get("start" + suffix), row.get("end" + suffix)
            require(type(row[key]) is bool)
            if row[key]:
                require(
                    isinstance(start, str) and isinstance(end, str) and start and end
                )
            windows.append(
                {
                    "profile": pid,
                    "kind": key,
                    "enabled": row[key],
                    "start": start,
                    "end": end,
                }
            )
    temporary = []
    sequences = []
    for name in ("scheduledTemporaryScenes", "sequencerEntries"):
        for row in vendor.get(name, []):
            pid = row.get("profileId")
            require(pid is None or pid in profiles)
            slot = {
                "profile": pid,
                "start": row["start"],
                "end": row["end"],
                "first": row.get("startSchedulerIndex"),
                "last": row["endSchedulerIndex"],
            }
            require(type(slot["last"]) is int and 0 <= slot["last"] < 16)
            if slot["first"] is not None:
                require(type(slot["first"]) is int and 0 <= slot["first"] < 16)
            if name == "scheduledTemporaryScenes":
                require(
                    row["nodeAddress"] in infos
                    and all(
                        isinstance(row[k], str) and row[k]
                        for k in ("sceneId", "start", "end")
                    )
                )
                temporary.append(
                    {**slot, "node": row["nodeAddress"], "sceneId": row["sceneId"]}
                )
            else:
                require(row["address"] in infos or row["address"] in groups)
                require(
                    slot["first"] is not None
                    and isinstance(row["action"], str)
                    and isinstance(row["weekdays"], str)
                    and type(row["start"]) is int
                    and type(row["end"]) is int
                )
                sequences.append(
                    {
                        **slot,
                        "address": row["address"],
                        "action": row["action"],
                        "weekdays": row["weekdays"],
                    }
                )
    subscenes = []
    for row in vendor.get("subsceneConfigurations", []):
        subscenes.append(
            {
                "address": row["address"],
                "channel": row["daliChannel"],
                "baseAfter": row["baseLightAfter"],
                **{f"level{i}": row[f"lightness{i}"] for i in range(1, 6)},
            }
        )
    return {
        "neighbors": neighbors,
        "reactions": reactions,
        "windows": windows,
        "temporary": temporary,
        "sequences": sequences,
        "subscenes": subscenes,
    }


def project(data, *, schema=2):
    vendor = data["steinel"]
    groups = indexed(vendor.get("groupInfos", []), "groupAddress")
    areas = indexed(vendor.get("areas", []), "id")
    zones = indexed(vendor.get("zones", []), "id")
    infos = indexed(vendor.get("nodeInfos", []), "nodeAddress")
    nodes = {address(n["unicastAddress"]): n for n in data["nodes"]}
    require(len(nodes) == len(data["nodes"]) and infos.keys() <= nodes.keys())
    occupied = set()
    for start, node in nodes.items():
        for offset, element in enumerate(node["elements"]):
            require(
                element["index"] == offset
                and start + offset < 0x8000
                and start + offset not in occupied
            )
            occupied.add(start + offset)
    ambient = indexed(vendor.get("presentAmbientLightLevelSensors", []), "id")
    motion = vendor.get("occupancySensors", [])
    for sensor in [*ambient.values(), *motion]:
        node = sensor["nodeAddress"]
        require(
            node in infos
            and node <= sensor["elementAddress"] < node + len(nodes[node]["elements"])
            and type(sensor["enabled"]) is bool
        )
    products = []
    for node, info in infos.items():
        zone = info.get("zoneId")
        group = info.get("groupAddress")
        if zone:
            require(zones[zone]["groupAddress"] == group)
        if group:
            require(group in groups)
        products.append(
            {
                "address": node,
                "name": nodes[node]["name"],
                "group": group,
                "zone": zone,
                "firmware": info.get("appVersion"),
            }
        )
    ref = "presentAmbientLightLevelSensorId"
    functions = []
    for group, row in groups.items():
        members = [n for n, i in infos.items() if i.get("groupAddress") == group]
        refs = {
            item[ref] for item in [row, *(infos[n] for n in members)] if item.get(ref)
        }
        require(len(refs) <= 1)
        leader = None
        if refs:
            leader = ambient[next(iter(refs))]
            require(leader["nodeAddress"] in members and leader["enabled"])

        def targets(model, members=members):
            return sorted(
                {
                    address(target)
                    for n in members
                    for e in nodes[n]["elements"]
                    for m in e["models"]
                    if m["modelId"].upper() == model
                    for target in m["subscribe"]
                }
            )

        def publications(sensors, members=members):
            return sorted(
                {
                    address(m["publish"]["address"])
                    for s in sensors
                    if s["nodeAddress"] in members and s["enabled"]
                    for m in nodes[s["nodeAddress"]]["elements"][
                        s["elementAddress"] - s["nodeAddress"]
                    ]["models"]
                    if m["modelId"].upper() == "1100" and m.get("publish")
                }
            )

        lux = publications([leader] if leader else [])
        if leader and leader.get("publicationGroupAddress"):
            require(lux == [leader["publicationGroupAddress"]])
        functions.append(
            {
                "group": group,
                "defaultScene": row.get("defaultSceneNumber"),
                "leader": leader["elementAddress"] if leader else None,
                "switch": targets("1000"),
                "dim": targets("1300"),
                "control": targets("130F"),
                "scene": targets("1203"),
                "motion": publications(motion),
                "lux": lux,
            }
        )
    profiles = indexed(vendor.get("profiles", []), "id")
    settings = [
        indexed(
            [
                row
                for row in vendor.get(section, [])
                if row.get("profileId") is not None
            ],
            "profileId",
        )
        for section in ("lightingSettings", "brightnessSettings")
    ]
    mapped = []
    for pid, p in profiles.items():
        light, brightness = (table.get(pid, {}) for table in settings)
        mapped.append(
            {
                "id": pid,
                "name": p["name"],
                "scene": p["sceneNumber"],
                "addresses": [
                    a["address"]
                    for a in vendor.get("addressProfiles", [])
                    if a["profileId"] == pid
                ],
                "mode": light.get("operatingMode"),
                "main": light.get("mainLightLevel"),
                "seconds": light.get("mainLightTime"),
                "base": light.get("baseLightLevel"),
                "baseSeconds": light.get("baseLightTime"),
                "lux": brightness.get("minAmbientLuxLevel"),
                "constant": brightness.get("constantLightingControl"),
            }
        )
    return {
        **(program_records(vendor, groups, profiles, infos) if schema >= 2 else {}),
        "network": data["meshName"],
        "areas": [{"id": k, "name": a["name"]} for k, a in areas.items()],
        "zones": [
            {"id": k, "area": z["areaId"], "group": z["groupAddress"]}
            for k, z in zones.items()
        ],
        "products": products,
        "functions": functions,
        "profiles": mapped,
        "sensors": [
            {
                "kind": kind,
                "node": s["nodeAddress"],
                "element": s["elementAddress"],
                "enabled": s["enabled"],
            }
            for kind, rows in (("motion", motion), ("lux", ambient.values()))
            for s in rows
        ],
        "groups": [address(g["address"]) for g in data.get("groups", [])],
        "scenes": [
            {
                "number": address(s["number"]),
                "name": s["name"],
                "members": list(map(address, s["addresses"])),
            }
            for s in data.get("scenes", [])
        ],
    }


def updated(raw, rows):
    """Apply one verified transaction to its matching product profiles only."""
    data = parse(raw)
    view = project(data)
    vendor = data["steinel"]
    nodes = {address(n["unicastAddress"]): n for n in data["nodes"]}
    infos = indexed(vendor["nodeInfos"], "nodeAddress")
    fields = {
        "threshold": ("brightnessSettings", "minAmbientLuxLevel", 100),
        "run_time": ("lightingSettings", "mainLightTime", 1000),
    }
    changed = False
    for row in rows:
        if row["state"] != "confirmed":
            continue
        node = row["address"]
        require(UUID(nodes[node]["UUID"]) == UUID(row["uuid"]))
        section, key, scale = fields[row["field"]]
        actual = row["actual"]
        require(
            actual == row["desired"]
            and type(actual) is int
            and 0 <= actual <= 0xFFFFFE
            and actual % scale == 0
        )
        scene = infos[node]["defaultSceneNumber"]
        (profile,) = [
            p
            for p in view["profiles"]
            if node in p["addresses"] and p["scene"] == scene
        ]
        require(profile["addresses"] == [node])
        setting = indexed(vendor[section], "profileId")[profile["id"]]
        require(
            type(setting[key]) is int
            and setting[key] * scale in (row["before"], actual)
        )
        setting[key] = actual // scale
        changed = True
    require(changed)
    result = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
    require(parse(result) == data)
    project(data)
    return result


def reconcile(base_raw, latest_raw, devices, rows=()):
    """Compare one network with a fresh gateway inventory, without issuing commands."""
    base, latest = parse(base_raw), parse(latest_raw)
    require(UUID(base["meshUUID"]) == UUID(latest["meshUUID"]))
    previous, current = project(base), project(latest)
    live = indexed(devices, "address")
    changes = {(r["address"], r["field"]): r for r in rows if r["state"] == "confirmed"}
    report = []
    approved = []

    def targets(data, view):
        infos = indexed(data["steinel"]["nodeInfos"], "nodeAddress")
        result = {}
        for node in data["nodes"]:
            addr = address(node["unicastAddress"])
            if addr not in infos:
                continue
            scene = infos[addr].get("defaultSceneNumber")
            candidates = [
                p
                for p in view["profiles"]
                if p["addresses"] == [addr] and p["scene"] == scene
            ]
            if len(candidates) == 1:
                result[addr] = (UUID(node["UUID"]), candidates[0])
        return result

    originals = targets(base, previous)
    incoming = targets(latest, current)
    for addr in sorted(originals.keys() | incoming.keys() | {a for a, _ in changes}):
        device = live.get(addr)
        if addr not in originals or addr not in incoming:
            report.append({"address": addr, "status": "identity"})
            continue
        uid, old = originals[addr]
        next_uid, new = incoming[addr]
        if (
            uid != next_uid
            or old["id"] != new["id"]
            or old["scene"] != new["scene"]
            or not device
            or UUID(device["uuid"]) != uid
        ):
            report.append({"address": addr, "status": "identity"})
            continue
        for field, k, scale in (
            ("threshold", "lux", 100),
            ("run_time", "seconds", 1000),
        ):
            original, remote = old[k], new[k]
            if original is None and remote is None:
                continue
            row = changes.get((addr, field))
            seen = device.get(field + "_seen_ms")
            fresh = (
                device.get("verified")
                and device.get("selected")
                and device.get("available")
                and not device.get("pending_controls")
                and seen
                and ((device["uptime_ms"] - seen) & 0xFFFFFFFF)
                < min(180000, device["stale_after_ms"])
                and 0 <= device[field] <= 0xFFFFFE
            )
            actual = device[field] / scale if fresh else None
            if not fresh or original is None or remote is None:
                status = "unverified"
            elif row and (
                UUID(row["uuid"]) != uid
                or row["before"] != original * scale
                or row["actual"] != device[field]
                or row["desired"] != device[field]
            ):
                status = "conflict"
            elif remote == actual:
                status = "equal"
            elif actual == original:
                status = "incoming"
            elif remote != original:
                status = "conflict"
            elif row and device[field] % scale == 0:
                status = "confirmed"
                approved.append(row)
            else:
                status = "unverified"
            report.append(
                {
                    "address": addr,
                    "field": field,
                    "base": original,
                    "incoming": remote,
                    "actual": actual,
                    "status": status,
                }
            )
    mergeable = (
        bool(approved)
        and all(r["status"] in ("equal", "incoming", "confirmed") for r in report)
        and all(r["field"] in ("threshold", "run_time") for r in changes.values())
    )
    return {"fields": report, "mergeable": mergeable, "cloudWrite": False}, updated(
        latest_raw, approved
    ) if mergeable else None


def preview_leader(raw, element):
    """Simulate one reassignment on a fresh parse. Return no deployable bytes."""
    return change_leader(parse(raw), element)


def change_leader(data, element):
    before = project(data)
    vendor = data["steinel"]
    sensors = indexed(vendor["presentAmbientLightLevelSensors"], "elementAddress")
    target = sensors[element]
    infos = indexed(vendor["nodeInfos"], "nodeAddress")
    group = infos[target["nodeAddress"]]["groupAddress"]
    members = [i for i in infos.values() if i.get("groupAddress") == group]
    row = indexed(vendor["groupInfos"], "groupAddress")[group]
    function = indexed(before["functions"], "group")[group]
    old = sensors[function["leader"]]
    require(
        old is not target
        and not target["enabled"]
        and not target.get("publicationGroupAddress")
    )
    require(
        all(
            s is old or not s["enabled"]
            for s in sensors.values()
            if infos[s["nodeAddress"]].get("groupAddress") == group
        )
    )
    require(
        all(
            s["elementAddress"] not in (element, old["elementAddress"])
            for s in vendor.get("occupancySensors", [])
        )
    )
    (destination,) = function["lux"]
    require(
        0xC000 <= destination <= 0xFEFF
        and destination in function["control"]
        and destination == old["publicationGroupAddress"]
    )
    nodes = {address(n["unicastAddress"]): n for n in data["nodes"]}

    def server(s):
        node = s["nodeAddress"]
        models = nodes[node]["elements"][s["elementAddress"] - node]["models"]
        (model,) = [m for m in models if m["modelId"].upper() == "1100"]
        return model

    source, receiver = server(old), server(target)
    key = source["publish"]["index"]
    require(
        not receiver.get("publish")
        and key in source["bind"]
        and key in receiver["bind"]
        and key in indexed(data["appKeys"], "index")
    )
    ref = "presentAmbientLightLevelSensorId"
    require(
        all(
            i.get(ref) != old["id"]
            for i in [*infos.values(), *vendor["groupInfos"]]
            if i.get("groupAddress") != group
        )
    )
    for item in [row, *members]:
        if item.get(ref) == old["id"]:
            item[ref] = target["id"]
    receiver["publish"] = source.pop("publish")
    target["publicationGroupAddress"] = old.pop("publicationGroupAddress")
    old["enabled"], target["enabled"] = False, True
    after = project(data)
    function["leader"] = element
    for s in before["sensors"]:
        if s["kind"] == "lux" and s["element"] in (element, old["elementAddress"]):
            s["enabled"] = s["element"] == element
    require(before == after)
    return after
