"""LPM1 commissioning projection for paired, blank controllers."""

import struct
from uuid import UUID

from lpcfg import mesh_key
from steinel import address, require

MODELS = {
    "1000": 1,
    "1300": 2,
    "130F": 4,
    "1100": 8,
    "1203": 16,
    "1206": 32,
    "1204": 64,
    "1200": 128,
    "1201": 256,
    "1207": 512,
    "1310": 1024,
    "05631001": 4096,
    "05631003": 8192,
    "1303": 16384,
    "1307": 32768,
}


def label(text):
    require(isinstance(text, str) and "\0" not in text)
    return text.encode()[:47].decode(errors="ignore").encode().ljust(48, b"\0")


def element(models, app):
    bits = group = 0
    for model in models:
        flag = MODELS.get(model["modelId"].upper(), 0)
        if app in model.get("bind", []):
            bits |= flag
            if flag == 8:
                target = (model.get("publish") or {}).get("address")
                if target and 0xC000 <= int(target, 16) <= 0xFEFF:
                    group = int(target, 16)
        elif flag == 1024:
            bits |= 2048
    return bits, group


def encode(data, sender):
    require(not data.get("partial") and type(sender) is int and 0 < sender < 0x8000)
    ranges = data["provisioners"][0]["allocatedUnicastRange"]
    require(
        any(
            address(r["lowAddress"]) <= sender <= address(r["highAddress"]) < 0x8000
            for r in ranges
        )
    )
    exclusions = data.get("networkExclusions", [])
    for exclusion in exclusions:
        require(sender not in {address(a) for a in exclusion["addresses"]})
    iv = data.get("ivIndex", max((e["ivIndex"] for e in exclusions), default=0))
    require(type(iv) is int and 0 <= iv <= 0xFFFFFFFF)
    nodes = data["nodes"]
    require(1 <= len(nodes) <= 16)
    occupied = {sender}
    uuids = set()
    for node in nodes:
        start = address(node["unicastAddress"])
        count = len(node["elements"])
        require(
            not node.get("excluded") and 1 <= count <= 8 and start + count <= 0x8000
        )
        elements = range(start, start + count)
        require(occupied.isdisjoint(elements))
        occupied.update(elements)
        uid = UUID(node.get("UUID") or node["uuid"])
        require(uid.int and uid not in uuids and any(mesh_key(node["deviceKey"])))
        uuids.add(uid)

    def score(app):
        total = 0
        for node in nodes:
            controls = 0
            for entry in node["elements"]:
                controls |= element(entry["models"], app["index"])[0] & 15
            if controls:
                total += 16 + controls.bit_count()
        return total, -app["index"]

    app = max(data["appKeys"], key=score)
    require(score(app)[0] > 0)
    (net,) = [row for row in data["netKeys"] if row["index"] == app["boundNetKey"]]
    require(
        net.get("phase", 0) == 0 and not net.get("oldKey") and not app.get("oldKey")
    )
    vendor = data["steinel"]
    scenes = {
        i["nodeAddress"]: i.get("defaultSceneNumber") or 6 for i in vendor["nodeInfos"]
    }
    reserved = {
        v["sceneNumber"] if isinstance(v, dict) else v
        for v in vendor.get("reservedSceneNumbers") or []
    }
    for item in (vendor.get("profiles") or []) + (vendor.get("groupInfos") or []):
        for field in (
            "sceneNumber",
            "defaultSceneNumber",
            "sensorNightmaticSceneNumber",
        ):
            if item.get(field):
                reserved.add(item[field])
    require(
        len(reserved) <= 64
        and all(type(i) is int and 0 <= i <= 65535 for i in reserved)
    )
    payload = bytearray(
        struct.pack(
            "<4sHHHI16s16s48s64HB",
            b"LPM1",
            net["index"],
            app["index"],
            sender,
            iv,
            mesh_key(net["key"]),
            mesh_key(app["key"]),
            label(data.get("meshName", "")),
            *sorted(reserved),
            *([0] * (64 - len(reserved))),
            len(nodes),
        )
    )
    for node in nodes:
        start = address(node["unicastAddress"])
        elements = node["elements"]
        payload.extend(
            struct.pack(
                "<HHHHB16s16s48s",
                start,
                int(node.get("cid", "0"), 16),
                int(node.get("pid", "0"), 16),
                scenes.get(start, 6),
                len(elements),
                UUID(node.get("UUID") or node["uuid"]).bytes,
                mesh_key(node["deviceKey"]),
                label(node.get("name", "")),
            )
        )
        for entry in elements:
            payload.extend(struct.pack("<HH", *element(entry["models"], app["index"])))
        payload.extend(bytes(4 * (8 - len(elements))))
    return bytes(payload)
