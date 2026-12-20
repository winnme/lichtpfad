"""Gateway policy, bounded backups and confirmed editor operations."""

import hashlib
import json
import os
import re
import secrets
import threading
import time
import zlib
from typing import Literal

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from pydantic import BaseModel, Field

import gateway_config

LOCK = threading.Lock()
PENDING = {}
ROUTES = {
    "groups": "/api/groups",
    "scenes": "/api/scenes",
    "schedules": "/api/schedules",
    "remove": "/api/v2/commission",
    "release": "/api/v2/release",
}
ACTIONS = {
    "groups": {"save", "forget", "apply", "remove", "restore", "mode", "dim"},
    "scenes": {
        "create",
        "continue",
        "overwrite",
        "targets",
        "rename",
        "delete",
        "discard",
        "recall",
    },
}
FIELDS = {
    "groups": {
        "action",
        "revision",
        "index",
        "value",
        "roles",
        "name",
        "adopt",
        "node",
        "model",
        "replace",
    },
    "scenes": {"action", "revision", "index", "value", "targets", "name"},
    "schedules": {
        "index",
        "name",
        "enabled",
        "days",
        "kind",
        "slot",
        "action",
        "solar",
        "minute",
        "brightness",
        "offset",
        "lat",
        "lon",
        "remove",
    },
}


def require(ok, detail="Gateway state changed"):
    if not ok:
        raise HTTPException(409, detail)


def role(options, user):
    roles = options.get("roles", [])
    if not roles:
        return "admin"
    return next(
        (entry["role"] for entry in roles if user and entry["user_id"] == user),
        "viewer",
    )


class Settings(BaseModel, extra="forbid"):
    project: str = Field(min_length=1, max_length=64)
    network: str = Field(min_length=1, max_length=64)
    journal: bool
    profile_writes: bool
    automatic_backup: bool
    archive_pairing: str | None = Field(default=None, pattern=r"^(?:[0-9a-fA-F]{84})?$")
    https: bool = False
    certificate: str = Field(default="", max_length=4096)


def preferences(db, net):
    row = db.execute(
        "SELECT value FROM settings WHERE key=?", ("policy/" + net,)
    ).fetchone()
    return json.loads(row[0]) if row else {}


def protect(directory, net, raw=None, encrypted=None):
    path = directory / "management.key"
    if not path.exists() and raw is not None:
        try:
            with os.fdopen(
                os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
            ) as stream:
                stream.write(secrets.token_bytes(32))
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            pass
    cipher = AESGCM(path.read_bytes())
    if raw is not None:
        nonce = secrets.token_bytes(12)
        return nonce + cipher.encrypt(nonce, raw, net.encode())
    return cipher.decrypt(encrypted[:12], encrypted[12:], net.encode())


def configure(db, directory, net, values, identity):
    data = values.model_dump(exclude={"archive_pairing"})
    previous = preferences(db, net)
    pairing = values.archive_pairing
    if pairing:
        record = bytes.fromhex(pairing)
        require(
            record[:4] == b"LPP1"
            and any(record[26:])
            and identity.get("pairing") == 1
            and record[4:10].hex() == identity["device"]
            and record[10:26].hex() == identity["network"],
            "Invalid pairing",
        )
        data["sealed"] = protect(directory, "pair/" + net, raw=record).hex()
    elif pairing is None and "sealed" in previous:
        data["sealed"] = previous["sealed"]
    db.execute(
        "INSERT OR REPLACE INTO settings VALUES(?,?)",
        ("policy/" + net, json.dumps(data)),
    )


def apply(db, directory, item, net):
    values = preferences(db, net)
    sealed = values.pop("sealed", None)
    if sealed:
        values["archive_pairing"] = protect(
            directory, "pair/" + net, encrypted=bytes.fromhex(sealed)
        ).hex()
    return item | values | {"net": net}


class Edit(BaseModel, extra="forbid"):
    resource: Literal["groups", "scenes", "schedules", "remove", "release"]
    fields: dict[str, int | str] = Field(max_length=16)


def validate(edit):
    params = edit.fields
    keys = FIELDS.get(edit.resource, set())
    require(params.keys() <= keys and "index" in params, "Unknown editor fields")
    if edit.resource in ACTIONS:
        require(params.get("action") in ACTIONS[edit.resource] and "revision" in params)
    elif params.get("remove") != 1:
        require(set(params) == keys - {"remove"}, "Incomplete schedule")
    for k, v in params.items():
        if k == "name":
            require(
                isinstance(v, str)
                and 0 < len(v.encode()) <= 32
                and not re.search(r'[\x00-\x1f"\\]', v)
            )
        elif k == "roles":
            require(isinstance(v, str) and re.fullmatch("[0-9a-f]{16}", v))
        elif k != "action" or edit.resource == "schedules":
            require(type(v) is int and 0 <= v <= 0xFFFFFFFF, "Invalid number")


def release(item, fetch):
    info = fetch(item, ROUTES["release"])
    prefix = info["prefix"]
    require(
        re.fullmatch("lichtpfad-esp32-(c3|c5|c6|c61|s3|s31|wroom-32)-gateway-v", prefix)
    )
    try:
        response = httpx.get(
            "https://api.github.com/repos/winnme/lichtpfad/releases/latest",
            timeout=10,
            trust_env=False,
        )
        response.raise_for_status()
        data = response.json()
        version = data["tag_name"].removeprefix("v")
        require(
            not data["prerelease"]
            and not data["draft"]
            and re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", version)
        )
        name = prefix + version + "-ota.bin"
        asset = next(a for a in data["assets"] if a["name"] == name)
        sha = asset["digest"].removeprefix("sha256:")
        require(
            re.fullmatch("[0-9a-f]{64}", sha)
            and 0 < asset["size"] <= info["size"] * 0.95
        )
        url = f"https://github.com/winnme/lichtpfad/releases/download/v{version}/{name}"
        require(asset["browser_download_url"] == url)
        return {"version": version, "sha256": sha, "size": asset["size"], "url": url}
    except (
        httpx.HTTPError,
        ValueError,
        TypeError,
        KeyError,
        StopIteration,
        AttributeError,
    ):
        raise HTTPException(502, "No verified board release") from None


def preview(item, net, edit, fetch, user):
    resource = edit.resource
    params = edit.fields.copy()
    route = ROUTES[resource]
    identity = fetch(item, "/api/v2/config/status")
    target = (identity["device"], identity["network"])
    summary = params.copy()
    if resource == "remove":
        require(
            set(params) == {"address", "uuid"} and fetch(item, route)["mode"] == "local"
        )
        proof = fetch(
            item, route, {"action": "remove-preview", "address": params["address"]}
        )
        require(
            proof["uuid"] == params["uuid"] and proof["address"] == params["address"]
        )
        params = {"action": "remove", "id": proof["id"], "confirm": proof["uuid"]}
    elif resource == "release":
        require(not params)
        info = fetch(item, route)
        require(not info["locked"], "Change factory password")
        params = release(item, fetch)
        require(
            tuple(map(int, params["version"].split(".")))
            > tuple(map(int, info["version"].split("-")[0].split("."))),
            "Already current",
        )
        summary = params | {"from": info["version"]}
    else:
        validate(edit)
        proof = fetch(item, route, params | {"preview": 1})
        require(proof.get("token"))
        params["confirm"] = proof["token"]
        if "destination" in proof:
            summary["destination"] = proof["destination"]
    token = secrets.token_urlsafe(24)
    PENDING[net] = (token, time.monotonic() + 60, user, target, resource, params)
    return {"token": token, "summary": summary}


def confirm(item, net, token, fetch, user):
    pending = PENDING.get(net)
    require(pending and pending[0] == token and pending[2] == user)
    _, deadline, _, target, resource, params = PENDING.pop(net)
    identity = fetch(item, "/api/v2/config/status")
    require((identity["device"], identity["network"]) == target)
    if resource == "release":
        require(release(item, fetch) == params)
    require(time.monotonic() < deadline, "Preview expired")
    fetch(item, ROUTES[resource], params)
    return {"resource": resource, "state": "submitted"}


def backup(directory, net, item, fetch, configuration):
    with LOCK, gateway_config.LOCK:
        status = fetch(item, "/api/v2/config/status")
        require(status.get("archive") and status["phase"] == 0 and status["bytes"] > 76)
        with gateway_config.client_connection(item) as client:
            blob = gateway_config.export(client)
        require(len(blob) == status["bytes"])
        records = []
        seen = set()
        for page in range(81):
            reply = fetch(item, "/api/backup?page=" + str(page))
            require(reply["version"] == 1)
            for index, data, crc in reply["records"]:
                require(
                    type(index) is int
                    and 0 <= index <= 1360
                    and index not in seen
                    and re.fullmatch("[0-9a-f]{54,256}", data)
                    and zlib.crc32(data.encode()) == crc
                )
                seen.add(index)
                records.append([index, data, crc])
        require(80 in seen and status == fetch(item, "/api/v2/config/status"))
        raw = json.dumps(records, separators=(",", ":")).encode()
        editor = {"version": 1, "records": records, "crc": zlib.crc32(raw)}
        payload = json.dumps(
            {
                "editor": editor,
                "configuration": configuration,
                "archive": blob.hex(),
                "device": status["device"],
                "network": status["network"],
                "revision": status["revision"],
            }
        ).encode()
        folder = backup_folder(directory, net)
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        name = str(time.time_ns())
        encrypted = protect(directory, "snapshot/" + net, raw=payload)
        tmp = folder / (name + ".tmp")
        tmp.write_bytes(encrypted)
        require(
            protect(directory, "snapshot/" + net, encrypted=tmp.read_bytes()) == payload
        )
        tmp.replace(folder / name)
        for old in backups(directory, net)[7:]:
            (folder / old).unlink()
        return name


def backup_folder(directory, net):
    return directory / "snapshots" / hashlib.sha256(net.encode()).hexdigest()


def backups(directory, net):
    return sorted(
        (
            f.name
            for f in backup_folder(directory, net).glob("*")
            if re.fullmatch("[0-9]{19}", f.name)
        ),
        reverse=True,
    )


def snapshot(directory, net, name):
    require(name in backups(directory, net))
    return json.loads(
        protect(
            directory,
            "snapshot/" + net,
            encrypted=(backup_folder(directory, net) / name).read_bytes(),
        )
    )


def neighbor_steps(mesh, edges):
    """Offer one reversible LC subscription at a time. Never change publications."""
    require(not mesh["busy"] and mesh["revision"], "Scan required")
    groups = {row[1]: (i, row) for i, row in enumerate(mesh["groups"]) if row[1]}
    results = []
    for edge in edges:
        source, target = edge["origin"], edge["target"]
        if source not in groups or target not in groups:
            results.append(edge | {"state": "missing-group"})
            continue
        index, (name, _, roles) = groups[source]
        receivers = groups[target][1][2]
        publishers = [
            m for m in mesh["members"] if m["verified"] and m["publication"] == source
        ]
        if not publishers:
            results.append(edge | {"state": "missing-publication"})
            continue
        base = {"revision": mesh["revision"], "index": index}
        count = 0
        for member in mesh["members"]:
            node = member["id"]
            if not int(receivers[node], 16) & 4:
                continue
            count += 1
            row = edge | {"address": member["address"]}
            if not member["verified"] or member["lc"] is None:
                row["state"] = "unverified"
            elif source in member["lc"]:
                row["state"] = "confirmed"
            elif not int(roles[node], 16) & 2:
                updated = (
                    roles[:node]
                    + format(int(roles[node], 16) | 2, "x")
                    + roles[node + 1 :]
                )
                row.update(
                    state="role",
                    fields=base
                    | {
                        "action": "save",
                        "name": name,
                        "value": source,
                        "roles": updated,
                    },
                )
            else:
                row.update(
                    state="subscribe",
                    fields=base | {"action": "apply", "model": 3, "node": node},
                )
            results.append(row)
        if not count:
            results.append(edge | {"state": "missing-receiver"})
    return results
