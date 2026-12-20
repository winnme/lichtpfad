"""Portable, password-protected recovery independent of the add-on key."""

import json
import os
import re
import zlib
from uuid import UUID

from cryptography.exceptions import InvalidTag

import lpcfg
import steinel
from steinel import require

LIMIT = 3 * lpcfg.LIMIT
MAGIC = b"LPR1"


def validate(record, password):
    require(
        set(record)
        == {"device", "network", "revision", "archive", "configuration", "editor"}
    )
    require(re.fullmatch("[0-9a-f]{12}", record["device"]))
    raw, revision, _ = lpcfg.decode(bytes.fromhex(record["archive"]), password)
    data = steinel.parse(raw)
    require(
        revision == record["revision"]
        and UUID(data["meshUUID"]).hex == record["network"]
    )
    editor = record["editor"]
    rows = editor["records"]
    require(
        editor["version"] == 1
        and len(rows) <= 1361
        and zlib.crc32(json.dumps(rows, separators=(",", ":")).encode())
        == editor["crc"]
    )
    seen = set()
    for index, value, crc in rows:
        require(
            type(index) is int
            and 0 <= index <= 1360
            and index not in seen
            and re.fullmatch("[a-f0-9]{54,256}", value)
            and zlib.crc32(value.encode()) == crc
        )
        seen.add(index)
    require(80 in seen)
    return raw


def seal(record, password):
    validate(record, password)
    header = MAGIC + os.urandom(28)
    body = json.dumps(record, separators=(",", ":")).encode()
    require(len(body) + 48 <= LIMIT)
    return header + lpcfg.cipher(password, header[4:20]).encrypt(
        header[20:], body, header
    )


def unpack(blob, password):
    require(48 < len(blob) <= LIMIT and blob.startswith(MAGIC))
    try:
        body = lpcfg.cipher(password, blob[4:20]).decrypt(
            blob[20:32], blob[32:], blob[:32]
        )
    except InvalidTag:
        raise ValueError("Invalid bundle") from None
    record = json.loads(body, object_pairs_hook=steinel.unique)
    return record, validate(record, password)
