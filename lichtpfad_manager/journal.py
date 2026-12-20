"""Receive a bounded, ordered gateway journal. No writes to the gateway."""

import json
import re
from uuid import UUID

from fastapi import HTTPException


def require(ok):
    if not ok:
        raise HTTPException(409, "Inconsistent gateway journal")


def number(value, lower, upper):
    require(type(value) is int and lower <= value <= upper)
    return value


def identity(value, length):
    require(
        isinstance(value, str)
        and re.fullmatch(f"[a-f0-9]{{{length}}}", value)
        and int(value, 16)
    )
    return value


def ingest(db, net, report):
    require(isinstance(report, dict))
    if report.get("journalSupported") is not True:
        return {"supported": False, "entries": []}
    network = identity(report.get("network"), 32)
    device = identity(report.get("device"), 12)
    sequence = number(report.get("sequence"), 0, 2**32 - 1)
    events = report.get("changes")
    require(isinstance(events, list) and len(events) == min(sequence, 16))
    key = "journal/" + net + "/" + device + "/" + network
    db.execute("BEGIN IMMEDIATE")
    saved = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    cursor = json.loads(saved[0]) if saved else {"sequence": 0, "missing": 0}
    require(sequence >= cursor["sequence"])
    first = sequence - len(events) + 1
    cursor["missing"] += max(0, first - cursor["sequence"] - 1)
    for position, event in enumerate(events, first):
        require(
            isinstance(event, dict)
            and number(event.get("sequence"), 1, 2**32 - 1) == position
        )
        field = event.get("field")
        require(field in ("threshold", "run_time"))
        before = number(event.get("before"), 0, 0xFFFFFF)
        actual = number(event.get("actual"), 0, 0xFFFFFE)
        require(before != actual)
        row = {
            "uuid": identity(event.get("uuid"), 32),
            "address": number(event.get("address"), 1, 0x7FFF),
            "network": network,
            "device": device,
            "sequence": position,
            "field": field,
            "before": before,
            "actual": actual,
            "desired": actual,
            "state": "confirmed",
        }
        encoded = json.dumps([row], sort_keys=True)
        if position <= cursor["sequence"]:
            record = db.execute(
                "SELECT result FROM transactions WHERE net=? AND action=? AND id=?",
                (net, key, cursor["ids"].get(str(position))),
            ).fetchone()
            require(record and record[0] == encoded)
            continue
        tx = db.execute(
            "INSERT INTO transactions(net,action,result) VALUES(?,?,?)",
            (net, key, encoded),
        )
        cursor.setdefault("ids", {})[str(position)] = tx.lastrowid
    cursor["sequence"] = sequence
    cursor["ids"] = {k: v for k, v in cursor.get("ids", {}).items() if int(k) >= first}
    db.execute(
        "INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
        (key, json.dumps(cursor)),
    )
    entries = [
        {"id": tx, **json.loads(raw)[0]}
        for tx, raw in db.execute(
            "SELECT id,result FROM transactions WHERE net=? AND action=? ORDER BY id DESC LIMIT 50",
            (net, key),
        )
    ]
    return {
        "supported": True,
        "sequence": sequence,
        "missing": cursor["missing"],
        "entries": entries,
    }


def validate_origin(rows, info, base):
    for row in rows:
        if "sequence" in row:
            require(
                row["device"] == info.get("device")
                and row["network"] == info.get("network") == UUID(base["meshUUID"]).hex
            )
