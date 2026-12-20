"""Authenticated archive exchange. No Mesh commands or sender-state imports."""

import hashlib
import hmac
import os
import secrets
import threading
import time
from pathlib import Path
from uuid import UUID

import httpx
from fastapi import HTTPException

import lpcfg
import steinel

LOCK = threading.Lock()
STAGED = {}
BASE = "/api/v2/config/"


def request(client, action, content=None, headers=None):
    if content is None:
        response = client.get(BASE + action)
    else:
        response = client.post(BASE + action, content=content, headers=headers)
    response.raise_for_status()
    return response.json()


def export(client):
    with client.stream("GET", BASE + "export") as response:
        response.raise_for_status()
        blob = bytearray()
        for block in response.iter_bytes(4096):
            steinel.require(len(blob) + len(block) <= lpcfg.LIMIT)
            blob.extend(block)
        steinel.require(blob.startswith(b"LPCF") and len(blob) > 76)
        return bytes(blob)


def proof(key, challenge, digest, verb):
    return hmac.digest(key, f"{verb}/{challenge}/{digest}".encode(), "sha256").hex()


def keep(directory, blob):
    directory = Path(directory) / "archives"
    directory.mkdir(mode=0o700, exist_ok=True)
    name = directory / (hashlib.sha256(blob).hexdigest() + ".lpcfg")
    if name.exists():
        steinel.require(name.read_bytes() == blob)
        return
    with os.fdopen(
        os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as stream:
        stream.write(blob)
        stream.flush()
        os.fsync(stream.fileno())


def stage(client, directory, net, body, password):
    optional = []
    if body.startswith(b"LPCF"):
        body, _, optional = lpcfg.decode(body, password)
    data = steinel.parse(body)
    view = steinel.project(data)
    info = request(client, "info")
    if info["phase"] != 0 or info["network"] != UUID(data["meshUUID"]).hex:
        raise HTTPException(409, "Busy or different network")
    (app,) = [a for a in data["appKeys"] if a["index"] == info["appIndex"]]
    device = info["device"]
    steinel.require(len(bytes.fromhex(device)) == 6)
    context = f"LPCF-pair-v1/{device}/{info['network']}".encode()
    key = hmac.digest(lpcfg.mesh_key(app["key"]), context, "sha256")
    challenge = info["challenge"]
    steinel.require(len(bytes.fromhex(challenge)) == 16)
    revision = info["revision"] + 1
    blob = lpcfg.encode(body, password, revision, optional)
    if len(blob) > info["capacity"]:
        raise HTTPException(507, "Insufficient archive capacity")
    if info["bytes"]:
        previous = export(client)
        steinel.require(len(previous) == info["bytes"])
        keep(directory, previous)
    keep(directory, blob)
    digest = hashlib.sha256(blob).hexdigest()
    headers = {
        "Content-Type": "application/octet-stream",
        "X-LP-SHA256": digest,
        "X-LP-Proof": proof(key, challenge, digest, "import"),
    }
    request(client, "import", blob, headers)
    try:
        result = request(client, "validate", b"")
        steinel.require(
            result["pending"] == revision
            and result["phase"] == 3
            and result["challenge"] == challenge
        )
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        request(
            client,
            "discard",
            b"",
            {"X-LP-Proof": proof(key, challenge, digest, "discard")},
        )
        raise
    token = secrets.token_urlsafe(24)
    STAGED[net] = (
        token,
        time.monotonic() + 270,
        revision,
        digest,
        {v: proof(key, challenge, digest, v) for v in ("commit", "discard")},
    )
    return {"token": token, "revision": revision, "bytes": len(blob), "view": view}


def finish(client, net, verb, token):
    staged = STAGED.get(net)
    if (
        not staged
        or not secrets.compare_digest(staged[0].encode(), token)
        or time.monotonic() > staged[1]
    ):
        raise HTTPException(409, "Preview expired")
    _, _, revision, digest, proofs = staged
    try:
        result = request(client, verb, b"", {"X-LP-Proof": proofs[verb]})
    except httpx.TransportError:
        result = request(client, "status")
    steinel.require(result["phase"] == 0)
    if verb == "commit":
        if (
            result["revision"] != revision
            or hashlib.sha256(export(client)).hexdigest() != digest
        ):
            raise HTTPException(502, "Backup readback mismatch")
    else:
        steinel.require(result["revision"] == revision - 1)
    del STAGED[net]
    return {
        "revision": result["revision"],
        "bytes": result["bytes"],
        "verified": verb == "commit",
    }


def exchange(item, net, directory, action, body, password, rows=None):
    auth = httpx.DigestAuth(item["username"], item["password"])
    with (
        LOCK,
        httpx.Client(
            base_url="http://" + item["host"], auth=auth, timeout=15, trust_env=False
        ) as client,
    ):
        if action in ("compare", "merge"):
            base, _, _ = lpcfg.decode(export(client), password)
            latest = (
                lpcfg.decode(body, password)[0] if body.startswith(b"LPCF") else body
            )
            devices = client.get("/api/v2/devices")
            devices.raise_for_status()
            report, merged = steinel.reconcile(
                base, latest, devices.json()["nodes"], rows or []
            )
            if action == "compare":
                return report
            if merged is None:
                raise HTTPException(409, "Unverified or conflicting settings")
            return merged
        if action == "stage":
            return stage(client, directory, net, body, password)
        if action in ("commit", "discard"):
            return finish(client, net, action, body)
        if action == "export":
            blob = export(client)
            lpcfg.decode(blob, password)
            return blob
        if action == "status":
            return request(client, "status")
        raise HTTPException(404)
