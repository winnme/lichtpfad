"""Authenticated archive exchange. No Mesh commands or sender-state imports."""

import hashlib
import hmac
import os
import secrets
import ssl
import struct
import threading
import time
from pathlib import Path
from uuid import UUID

import httpx
from cryptography import x509
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding
from fastapi import HTTPException

import journal
import lpcfg
import mesh_setup
import profile_runtime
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


def seal_areas(payload, info, blob, app):
    challenge = bytes.fromhex(info["challenge"])
    steinel.require(len(challenge) == 16)
    digest = hashlib.sha256(blob).hexdigest()
    context = f"LPA1/{info['device']}/{info['network']}/{digest}".encode()
    key = hmac.digest(lpcfg.mesh_key(app["key"]), context, "sha256")
    nonce = os.urandom(12)
    return challenge + nonce + AESGCM(key).encrypt(nonce, payload, challenge)


def archive_key(info, data, pairing):
    if info.get("pairing", 0) == 1:
        if not isinstance(pairing, str):
            raise HTTPException(409, "This device requires its archive pairing")
        record = bytes.fromhex(pairing)
        steinel.require(
            len(record) == 42 and record[:4] == b"LPP1" and any(record[26:])
        )
        if (
            record[4:10].hex() != info["device"]
            or record[10:26].hex() != info["network"]
        ):
            raise HTTPException(409, "Pairing does not match this gateway and network")
        return {"key": record[26:].hex()}
    if pairing or info.get("pairing", 0) != 0 or info.get("archiveOnly"):
        raise HTTPException(409, "Incompatible archive pairing")
    (app,) = [a for a in data["appKeys"] if a["index"] == info["appIndex"]]
    return app


def sender_path(directory, network, sender):
    slot = hashlib.sha256(
        UUID(network).bytes + sender.to_bytes(2, "little")
    ).hexdigest()
    return Path(directory) / ("sender-" + slot)


def reserve_sender(path, digest):
    # A missing acknowledgement cannot prove that the ESP did not commit.
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise HTTPException(409, "Sender address already reserved") from None
    with os.fdopen(fd, "wb") as stream:
        stream.write(digest.encode())
        stream.flush()
        os.fsync(stream.fileno())
    parent = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def stage(
    client, directory, net, body, password, *, profiles=False, pairing=None, sender=None
):
    optional = []
    if body.startswith(b"LPCF"):
        body, _, optional = lpcfg.decode(body, password)
    data = steinel.parse(body)
    view = steinel.project(data)
    info = request(client, "info")
    if info["phase"] != 0 or info["network"] != UUID(data["meshUUID"]).hex:
        raise HTTPException(409, "Busy or different network")
    app = archive_key(info, data, pairing)
    device = info["device"]
    steinel.require(len(bytes.fromhex(device)) == 6)
    context = f"LPCF-pair-v1/{device}/{info['network']}".encode()
    key = hmac.digest(lpcfg.mesh_key(app["key"]), context, "sha256")
    challenge = info["challenge"]
    steinel.require(len(bytes.fromhex(challenge)) == 16)
    revision = info["revision"] + 1
    blob = lpcfg.encode(body, password, revision, optional)
    targets = []
    reservation = None
    if sender is not None:
        if (
            profiles
            or info.get("bootstrapFormat") != 1
            or info.get("pairing") != 1
            or not info.get("archiveOnly")
        ):
            raise HTTPException(409, "Mesh setup requires a blank paired gateway")
        sealed = seal_areas(mesh_setup.encode(data, sender), info, blob, app)
        reservation = sender_path(directory, data["meshUUID"], sender)
        if reservation.exists():
            raise HTTPException(409, "Sender address already reserved")
    if profiles:
        if info.get("profileFormat") != 1:
            raise HTTPException(409, "Gateway does not support profile staging")
        areas, _ = area_plan(data)
        rows = profile_runtime.resolve(data)
        payload = (
            b"LPA2"
            + struct.pack("<H", len(areas))
            + areas
            + profile_runtime.encode(blob, rows)
        )
        sealed = seal_areas(payload, info, blob, app)
        targets = [
            dict(zip(profile_runtime.FIELDS, values, strict=True))
            for _, values, _, _ in rows.values()
        ]
    if len(blob) > info["capacity"]:
        raise HTTPException(507, "Insufficient archive capacity")
    if info["bytes"]:
        previous = export(client)
        steinel.require(len(previous) == info["bytes"])
        if profiles:
            old, old_revision, _ = lpcfg.decode(previous, password)
            steinel.require(old_revision == info["revision"])
            profile_runtime.require_same_installation(steinel.parse(old), data)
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
        if profiles or sender is not None:
            response = request(
                client, "areas", sealed, {"Content-Type": "application/octet-stream"}
            )
            steinel.require(
                response["pending"] == revision
                and (
                    response["sender"] == sender
                    if sender is not None
                    else response["profiles"] == len(targets)
                )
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
    proofs = {v: proof(key, challenge, digest, v) for v in ("commit", "discard")}
    if sender is not None and info.get("setupRestart") is True:
        proofs["restart"] = proof(key, challenge, digest, "restart")
    STAGED[net] = (
        token,
        time.monotonic() + 270,
        revision,
        digest,
        proofs,
        len(targets) if sender is None else 1,
        reservation,
    )
    return {
        "token": token,
        "revision": revision,
        "bytes": len(blob),
        "view": view,
        "targets": targets,
        **(
            {"sender": sender, "setupRestart": "restart" in proofs}
            if sender is not None
            else {}
        ),
        "archiveOnly": info.get("archiveOnly", False),
        "pairing": info.get("pairing", 0),
    }


def finish(client, net, verb, token):
    if verb not in ("commit", "discard"):
        raise HTTPException(400, "Invalid commit action")
    staged = STAGED.get(net)
    if (
        not staged
        or not secrets.compare_digest(staged[0].encode(), token)
        or time.monotonic() > staged[1]
    ):
        raise HTTPException(409, "Preview expired")
    _, _, revision, digest, proofs, count, reservation = staged
    if verb == "commit" and reservation is not None:
        reserve_sender(reservation, digest)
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
    restarting = False
    if verb == "commit" and "restart" in proofs:
        # The archive has already been verified. A lost acknowledgement must
        # never cause a second commit or undo the sender reservation.
        try:
            reply = request(client, "restart", b"", {"X-LP-Proof": proofs["restart"]})
            restarting = isinstance(reply, dict) and reply.get("restarting") is True
        except (httpx.HTTPError, ValueError):
            pass
    return {
        "revision": result["revision"],
        "bytes": result["bytes"],
        "verified": verb == "commit",
        "archiveOnly": result.get("archiveOnly", False),
        "pairing": result.get("pairing", 0),
        "restartRequired": verb == "commit" and count > 0 and not restarting,
        "restarting": restarting,
    }


def exchange(item, net, directory, action, body, password, rows=None):
    with LOCK, client_connection(item) as client:
        if action in ("roster", "roster-export"):
            import roster

            return roster.reconcile(
                export(client), body, password, action == "roster-export"
            )
        if action in ("area-preview", "area-save"):
            return area_exchange(
                client, net, action, body, password, pairing=item.get("archive_pairing")
            )
        if action in ("compare", "merge"):
            base, _, _ = lpcfg.decode(export(client), password)
            if any("sequence" in r for r in rows or []):
                journal.validate_origin(
                    rows, request(client, "status"), steinel.parse(base)
                )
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
        if action in ("stage", "stage-profiles", "stage-mesh"):
            sender = None
            if action == "stage-mesh":
                steinel.require(len(body) > 2)
                sender = int.from_bytes(body[:2], "little")
                body = body[2:]
            return stage(
                client,
                directory,
                net,
                body,
                password,
                profiles=action == "stage-profiles",
                sender=sender,
                pairing=item.get("archive_pairing"),
            )
        if action in ("commit", "discard"):
            return finish(client, net, action, body)
        if action == "export":
            blob = export(client)
            lpcfg.decode(blob, password)
            return blob
        if action == "status":
            return request(client, "status")
        raise HTTPException(404)


AREA_PREVIEWS = {}


def area_plan(data):
    """Compile explicit physical sensor roles for the read-only ESP area devices."""
    view = steinel.project(data)
    nodes = {steinel.address(n["unicastAddress"]): n for n in data["nodes"]}
    functions = steinel.indexed(view["functions"], "group")
    areas = steinel.indexed(view["areas"], "id")
    steinel.require(0 < len(areas) <= 16 and len(view["products"]) <= 16)
    steinel.require(all(z["area"] in areas for z in view["zones"]))
    result = bytearray(b"LPA1")
    result.append(len(areas))
    preview = []
    seen = set()
    for area in areas.values():
        (zone,) = [z for z in view["zones"] if z["area"] == area["id"]]
        group = zone["group"]
        role = functions[group]
        members = [p for p in view["products"] if p["zone"] == zone["id"]]
        name = area["name"].encode()
        steinel.require(
            group not in seen
            and 0xC000 <= group <= 0xFEFF
            and members
            and 0 < len(name) <= 32
            and all(c >= 32 and c not in (34, 92) for c in name)
        )
        seen.add(group)
        (lux,) = role["lux"] or [0]
        (motion,) = role["motion"] or [0]
        steinel.require(all(not g or 0xC000 <= g <= 0xFEFF for g in (motion, lux)))
        result.extend(
            struct.pack("<HHHBB", group, motion, lux, len(name), len(members))
        )
        result.extend(name)
        leaders = motions = 0
        for product in members:
            address = product["address"]
            node = nodes[address]
            identity = UUID(node["UUID"])
            steinel.require(identity.int and product["group"] == group)
            offsets = []
            for kind in ("lux", "motion"):
                enabled = [
                    s["element"]
                    for s in view["sensors"]
                    if s["node"] == address and s["kind"] == kind and s["enabled"]
                ]
                if kind == "lux":
                    enabled = [e for e in enabled if e == role["leader"]]
                if not enabled:
                    offsets.append(255)
                    continue
                (element,) = enabled
                offset = element - address
                steinel.require(0 <= offset < 255)
                offsets.append(offset)
            leaders += int(offsets[0] != 255)
            motions += int(offsets[1] != 255)
            result.extend(struct.pack("<H16sBB", address, identity.bytes, *offsets))
        steinel.require(
            leaders == int(bool(lux))
            and bool(motions) == bool(motion)
            and bool(role["leader"]) == bool(lux)
        )
        preview.append(
            {
                "name": area["name"],
                "group": group,
                "leader": role["leader"],
                "motion": motions,
                "members": len(members),
            }
        )
    return bytes(result), preview


def area_exchange(client, net, action, body, password, *, pairing=None):
    if action == "area-preview":
        AREA_PREVIEWS.pop(net, None)
        info = request(client, "info")
        if info.get("areaFormat") != 1 or info["phase"] or not info["bytes"]:
            raise HTTPException(
                409, "An idle gateway with area support and a backup is required"
            )
        blob = export(client)
        raw, revision, _ = lpcfg.decode(blob, password)
        data = steinel.parse(raw)
        network = UUID(data["meshUUID"]).hex
        device = info["device"]
        challenge = bytes.fromhex(info["challenge"])
        steinel.require(
            info["network"] == network
            and revision == info["revision"]
            and len(challenge) == 16
            and len(bytes.fromhex(device)) == 6
        )
        app = archive_key(info, data, pairing)
        payload, preview = area_plan(data)
        sealed = seal_areas(payload, info, blob, app)
        token = secrets.token_urlsafe(24)
        AREA_PREVIEWS[net] = (
            token,
            time.monotonic() + 270,
            sealed,
            revision,
            len(preview),
        )
        return {
            "token": token,
            "areas": preview,
            "revision": revision,
            "bytes": len(blob),
        }
    staged = AREA_PREVIEWS.get(net)
    if (
        not staged
        or not secrets.compare_digest(staged[0].encode(), body)
        or time.monotonic() > staged[1]
    ):
        raise HTTPException(409, "Area preview expired")
    del AREA_PREVIEWS[net]
    _, _, sealed, revision, count = staged
    result = request(
        client, "areas", sealed, {"Content-Type": "application/octet-stream"}
    )
    steinel.require(
        result["savedAreas"] == count
        and result["revision"] == revision
        and result["restartRequired"] is True
    )
    return result


def client_connection(item, timeout=15):
    verify = True
    if certificate := item.get("certificate"):
        if not item.get("https") or certificate.count("-----BEGIN") != 1:
            raise ValueError("Expected one HTTPS certificate")
        cert = x509.load_pem_x509_certificate(certificate.encode("ascii"))
        verify = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        verify.load_verify_locations(
            cadata=ssl.DER_cert_to_PEM_cert(cert.public_bytes(Encoding.DER))
        )
        verify.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    return httpx.Client(
        verify=verify,
        base_url=("https://" if item.get("https") else "http://") + item["host"],
        auth=httpx.DigestAuth(item["username"], item["password"]),
        timeout=timeout,
        trust_env=False,
    )
