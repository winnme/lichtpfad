"""Reconcile an authoritative new export without manufacturing device credentials."""

import hashlib
import struct
from uuid import UUID

import editor
import lpcfg
import steinel
from steinel import require


def binding_map(node):
    result = {}
    for e in node["elements"]:
        for model in e["models"]:
            key = e["index"], model["modelId"].upper()
            require(key not in result)
            indices = model.get("bind", [])
            require(all(type(i) is int and 0 <= i <= 4095 for i in indices))
            result[key] = tuple(sorted(indices))
    return result


def binding_changes(first, last):
    before, after = binding_map(first), binding_map(last)
    return [
        {
            "element": element,
            "model": model,
            "before": before.get((element, model)),
            "after": after.get((element, model)),
        }
        for element, model in sorted(before.keys() | after.keys())
        if before.get((element, model)) != after.get((element, model))
    ]


def roster(data):
    require(not data.get("partial"))
    view = steinel.project(data)
    products = steinel.indexed(view["products"], "address")
    nodes = {}
    ids = set()
    keys = set()
    for node in data["nodes"]:
        address = steinel.address(node["unicastAddress"])
        uid = UUID(node.get("UUID") or node["uuid"])
        key = lpcfg.mesh_key(node["deviceKey"])
        require(
            uid.int
            and uid not in ids
            and any(key)
            and key not in keys
            and address < 32768
            and 1 <= len(node["elements"]) <= 8
            and not node.get("excluded")
        )
        keys.add(key)
        ids.add(uid)
        nodes[address] = (uid, node, products.get(address, {}))
    require(len(nodes) <= 16)
    return nodes


def signature(node):
    return tuple(
        tuple(sorted(m["modelId"].upper() for m in e["models"]))
        for e in node["elements"]
    )


def settings(data, address):
    result = {}
    for i, (field, _, _) in enumerate(editor.fields(data)):
        if field.get("targets") != [address] or field["field"] == "name":
            continue
        key = field["scene"], field["field"]
        require(key not in result)
        result[key] = (i, field["value"])
    return result


def replacement_allowed(source_entry, target_entry, apps):
    _, source, src = source_entry
    _, target, dst = target_entry
    if not (
        src
        and dst
        and src["group"] == dst["group"]
        and src["zone"] == dst["zone"]
        and all(
            source.get(k) and source.get(k) == target.get(k) for k in ("cid", "pid")
        )
        and str(source["cid"]).upper() == "0563"
        and str(source["pid"]) != "0000"
        and signature(source) == signature(target)
        and not binding_changes(source, target)
    ):
        return False
    bindings = binding_map(source)
    controls = [e for e, m in bindings if m == "130F"]
    if len(controls) != 1:
        return False
    e = controls[0]
    return bool(apps.intersection(bindings[e, "130F"], bindings.get((e, "1310"), ())))


def compare(base, latest, old=0, new=0):
    before, after = map(steinel.parse, (base, latest))
    require(UUID(before["meshUUID"]) == UUID(after["meshUUID"]))
    for key in ("netKeys", "appKeys"):
        require(
            steinel.indexed(before[key], "index")
            == steinel.indexed(after[key], "index")
        )
    first, last = roster(before), roster(after)
    removed = first.keys() - last.keys()
    added = last.keys() - first.keys()
    occupied = {
        a + i for a, (_, n, _) in first.items() for i in range(len(n["elements"]))
    }
    for a in first.keys() & last.keys():
        uid, n, _ = first[a]
        other, m, _ = last[a]
        require(
            uid == other
            and n["deviceKey"] == m["deviceKey"]
            and len(n["elements"]) == len(m["elements"])
        )
    for a in added:
        uid, n, _ = last[a]
        require(
            all(
                uid != prior and n["deviceKey"].lower() != prev["deviceKey"].lower()
                for prior, prev, _ in first.values()
            )
        )
        require(occupied.isdisjoint(range(a, a + len(n["elements"]))))

    def describe(nodes, addresses):
        return [
            {
                "address": a,
                "name": nodes[a][1].get("name", ""),
                "group": nodes[a][2].get("group"),
            }
            for a in sorted(addresses)
        ]

    apps = {app["index"] for app in before["appKeys"]}
    result = {
        "pairs": [
            [a, b]
            for a in sorted(removed)
            for b in sorted(added)
            if replacement_allowed(first[a], last[b], apps)
        ],
        "removed": describe(first, removed),
        "added": describe(last, added),
        "retained": len(first) - len(removed),
        "changes": [],
        "bindings": [
            {"address": a, **diff}
            for a in sorted(first.keys() & last.keys())
            for diff in binding_changes(first[a][1], last[a][1])
        ],
    }
    if not (old or new):
        return result, latest
    require([old, new] in result["pairs"])
    values = settings(before, old)
    targets = settings(after, new)
    require(values and values.keys() == targets.keys())
    changes = []
    for key, (_, value) in values.items():
        i, current = targets[key]
        if not editor.same(value, current):
            changes.append({"index": i, "before": current, "after": value})
            result["changes"].append(
                {"scene": key[0], "field": key[1], "before": current, "after": value}
            )
    if not changes:
        return result, latest
    return result, editor.apply(
        latest,
        1,
        {
            "revision": "1",
            "source": hashlib.sha256(latest).hexdigest(),
            "changes": changes,
        },
    )


def reconcile(archive, body, password, download):
    base, revision, extras = lpcfg.decode(archive, password)
    old, new = struct.unpack_from("<HH", body)
    token = body[4:36]
    incoming = body[36:]
    require(0 < len(incoming) <= lpcfg.LIMIT)
    if incoming.startswith(b"LPCF"):
        incoming, _, extensions = lpcfg.decode(incoming, password)
        require(not extras or extras == extensions)
        extras = extensions
    report, updated = compare(base, incoming, old, new)
    digest = hashlib.sha256(
        hashlib.sha256(archive).digest() + body[:4] + body[36:]
    ).digest()
    if download:
        require(token == digest)
        return lpcfg.encode(updated, password, revision + 1, extras)
    return report | {"review": digest.hex()}
