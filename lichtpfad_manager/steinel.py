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


def project(data):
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
        indexed(vendor.get(section, []), "profileId")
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
