"""Portable LPCF v1. Never activate sender state from an archive."""

import gzip
import io
import os
import struct
import threading
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from steinel import address, parse, project, require

HEADER = struct.Struct("<4sHH16sQ16s12s")
TLV = struct.Struct("<HI")
LIMIT = 4 * 1024 * 1024
KDF_LOCK = threading.Lock()
FIELDS = {
    2: "areas id name",
    3: "zones id area group",
    4: "products address name group zone firmware",
    5: "functions group defaultScene leader switch dim control scene motion lux",
    6: "profiles id name scene addresses mode main seconds base baseSeconds lux constant",
    7: "sensors kind node element enabled",
    8: "scenes number name members",
    15: "neighbors source target",
    16: "reactions profile level backlight",
    17: "windows profile kind enabled start end",
    18: "temporary node sceneId profile start end first last",
    19: "sequences address action profile weekdays start end first last",
    20: "subscenes address channel level1 level2 level3 level4 level5 baseAfter",
}


def cipher(password, salt):
    require(12 <= len(password) <= 512)
    with KDF_LOCK:
        key = Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(password)
    return AESGCM(key)


def record(tag, payload):
    return TLV.pack(tag, len(payload)) + payload


def records(body):
    pos = 0
    while pos < len(body):
        require(pos + TLV.size <= len(body))
        tag, size = TLV.unpack_from(body, pos)
        pos += TLV.size
        require(pos + size <= len(body))
        yield tag, body[pos : pos + size]
        pos += size


def value(v):
    if isinstance(v, str):
        return v.encode()
    if isinstance(v, list):
        return b"".join(struct.pack("<H", address(a)) for a in v)
    return struct.pack("<I", v)


def mesh_key(hexadecimal):
    raw = bytes.fromhex(hexadecimal)
    require(len(raw) == 16)
    return raw


def operational(data, schema=2):
    view = project(data, schema=schema)
    yield record(1, view["network"].encode())
    for tag, layout in FIELDS.items():
        if tag >= 15 and schema == 1:
            continue
        name, *fields = layout.split()
        for row in view[name]:
            yield record(
                tag,
                b"".join(
                    record(i, value(row[k]))
                    for i, k in enumerate(fields, 1)
                    if row[k] is not None
                ),
            )
    yield record(9, value(view["groups"]))
    networks = set()
    for tag, name in [(10, "netKeys"), (11, "appKeys")]:
        seen = set()
        for row in data[name]:
            index = row["index"]
            require(type(index) is int and 0 <= index <= 4095 and index not in seen)
            seen.add(index)
            prefix = struct.pack("<H", index)
            if tag == 11:
                require(row["boundNetKey"] in networks)
                prefix += struct.pack("<H", row["boundNetKey"])
            yield record(tag, prefix + mesh_key(row["key"]))
        if tag == 10:
            networks = seen
    products = {p["address"] for p in view["products"]}
    for node in data["nodes"]:
        start = address(node["unicastAddress"])
        if start not in products:
            continue
        yield record(12, struct.pack("<H", start) + mesh_key(node["deviceKey"]))
        for element in node["elements"]:
            for model in element["models"]:
                binds = model.get("bind", [])
                require(all(b in seen for b in binds))
                yield record(
                    13,
                    struct.pack(
                        "<HHIH",
                        start,
                        start + element["index"],
                        int(model["modelId"], 16),
                        len(binds),
                    )
                    + b"".join(struct.pack("<H", i) for i in binds)
                    + value(model.get("subscribe", [])),
                )


def encode(raw, password, revision=1, extensions=()):
    require(len(raw) <= LIMIT and 0 < revision < 2**64)
    data = parse(raw)
    salt, nonce = os.urandom(16), os.urandom(12)
    header = HEADER.pack(
        b"LPCF", 1, 2, UUID(data["meshUUID"]).bytes, revision, salt, nonce
    )
    body = bytearray(b"".join(operational(data)))
    body.extend(record(14, gzip.compress(raw, mtime=0)))
    for tag, payload in extensions:
        require(32768 <= tag <= 65535)
        body.extend(record(tag, payload))
    require(len(body) + HEADER.size + 16 <= LIMIT)
    return header + cipher(password, salt).encrypt(nonce, bytes(body), header)


def decode(blob, password):
    require(HEADER.size + 16 < len(blob) <= LIMIT)
    header = blob[: HEADER.size]
    magic, version, schema, network, revision, salt, nonce = HEADER.unpack(header)
    require((magic, version) == (b"LPCF", 1) and schema in (1, 2) and revision > 0)
    try:
        body = cipher(password, salt).decrypt(nonce, blob[HEADER.size :], header)
    except InvalidTag:
        raise ValueError("Authentication failed") from None
    extensions = []
    raw = None
    ops = bytearray()
    for tag, payload in records(body):
        if tag >= 32768:
            extensions.append((tag, payload))
        elif tag == 14:
            require(raw is None)
            with gzip.GzipFile(fileobj=io.BytesIO(payload)) as archive:
                raw = archive.read(LIMIT + 1)
            require(len(raw) <= LIMIT)
        else:
            require(1 <= tag <= 13 or (schema == 2 and 15 <= tag <= 20))
            ops.extend(record(tag, payload))
    require(raw is not None)
    data = parse(raw)
    require(
        UUID(data["meshUUID"]).bytes == network
        and ops == b"".join(operational(data, schema))
    )
    return raw, revision, extensions


# Optional extension. The ordinary payload stays usable by older readers.
ORIGIN = 0x8101
ORIGIN_PREFIX = b"LPO1"


def original(raw, extensions):
    copies = [
        payload[4:]
        for tag, payload in extensions
        if tag == ORIGIN and payload.startswith(ORIGIN_PREFIX)
    ]
    if not copies:
        return raw
    require(len(copies) == 1)
    with gzip.GzipFile(fileobj=io.BytesIO(copies[0])) as stream:
        source = stream.read(LIMIT + 1)
    require(0 < len(source) <= LIMIT)
    data = parse(source)
    require(UUID(data["meshUUID"]) == UUID(parse(raw)["meshUUID"]))
    project(data)
    return source


def preserve_original(raw, extensions):
    if any(
        tag == ORIGIN and value.startswith(ORIGIN_PREFIX) for tag, value in extensions
    ):
        original(raw, extensions)
        return extensions
    return [*extensions, (ORIGIN, ORIGIN_PREFIX + gzip.compress(raw, mtime=0))]
