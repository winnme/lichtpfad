"""Offline-only activation rehearsal. No gateway credentials or networking."""

import struct
import subprocess
import threading

from fastapi import HTTPException

import gateway_config
import lpcfg
import profile_runtime
import steinel
from profile_runtime import FIELDS
from steinel import require

RUNNER = "/app/lpcfg-simulator"
LOCK = threading.Lock()


def resolve(raw):
    data = steinel.parse(raw)
    gateway_config.area_plan(data)
    return profile_runtime.resolve(data)


def frame(body):
    return struct.pack("<I", len(body)) + body


def image(blob, rows):
    return frame(blob) + frame(profile_runtime.encode(blob, rows))


def rehearse(blob, password):
    if not LOCK.acquire(blocking=False):
        raise HTTPException(409, "Rehearsal busy")
    try:
        raw, rev, extensions = lpcfg.decode(blob, password)
        original = lpcfg.original(raw, extensions)
        require(original != raw and 1 < rev < 2**64 - 1)
        before_data, after_data = steinel.parse(original), steinel.parse(raw)
        for key in ("appKeys", "netKeys"):
            require(before_data[key] == after_data[key])

        def credentials(data):
            return {
                steinel.address(n["unicastAddress"]): (
                    n.get("UUID"),
                    n.get("deviceKey"),
                )
                for n in data["nodes"]
            }

        require(credentials(before_data) == credentials(after_data))
        old = resolve(original)
        new = resolve(raw)
        require(old.keys() == new.keys() and all(old[a][0] == new[a][0] for a in old))
        # Reconstruct a baseline from the embedded source. The rollback is
        # a new revision and does not reset a sequence or any sender state.
        base = lpcfg.encode(original, password, 1)
        restored = lpcfg.encode(original, password, rev + 1)
        check, revision, _ = lpcfg.decode(restored, password)
        require(check == original and revision == rev + 1)
        payload = image(base, old) + image(blob, new) + image(restored, old)
        try:
            result = subprocess.run(
                [RUNNER], input=payload, stdout=subprocess.PIPE, timeout=10, check=True
            )
        except (subprocess.SubprocessError, OSError):
            raise HTTPException(422, "Simulated activation failed") from None
        lines = result.stdout.splitlines()
        require(len(lines) == len(new))
        products = []
        for (addr, (_, expected, name, _)), line in zip(
            new.items(), lines, strict=True
        ):
            *values, mask = map(int, line.split())
            actual = tuple(values)
            previous = old[addr][1]
            confirmed = [
                k
                for k in ("lux", "seconds")
                if previous[FIELDS.index(k)] != expected[FIELDS.index(k)]
            ]
            require(mask == int("lux" in confirmed) + 2 * int("seconds" in confirmed))
            require(actual == expected)
            products.append(
                {
                    "name": name,
                    "confirmed": confirmed,
                    "before": dict(zip(FIELDS, old[addr][1], strict=True)),
                    "active": dict(zip(FIELDS, actual, strict=True)),
                }
            )
        return {"revision": str(rev), "restored": str(rev + 1), "products": products}
    finally:
        LOCK.release()
