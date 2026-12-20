"""Reconcile an authoritative new export without manufacturing device credentials."""

import hashlib
import struct
from uuid import UUID

import editor
import lpcfg
import steinel
from steinel import require


def roster(data):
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

    result = {
        "removed": describe(first, removed),
        "added": describe(last, added),
        "retained": len(first) - len(removed),
        "changes": [],
    }
    if not (old or new):
        return result, latest
    require(old in removed and new in added)
    _, source, src = first[old]
    _, target, dst = last[new]
    require(
        src
        and dst
        and src["group"] == dst["group"]
        and src["zone"] == dst["zone"]
        and signature(source) == signature(target)
    )
    for k in ("cid", "pid"):
        require(source.get(k) == target.get(k))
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
