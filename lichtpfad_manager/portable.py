"""Ingress-only backup conversion and read-only cloud access."""

import hashlib
import json
import os
import re
import secrets
import struct
import tempfile
import threading
import zlib

import httpx
from cryptography.exceptions import InvalidTag
from fastapi import HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

import editor
import gateway_config
import lpcfg
import steinel

LOCK = threading.Lock()
QUERY = "/changes?since=4102444800&force_full_personal_sync=true&force_full_translation_sync=false"
NETWORK = re.compile(
    r"[a-fA-F0-9]{32}|[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"
)


def download(name, data):
    return Response(
        data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def history(directory, action, password, payload):
    folder = directory / "archives"
    with gateway_config.LOCK:
        if action == "history":
            steinel.require(not payload)
            entries = []
            for path in folder.glob("*.lpcfg"):
                if (
                    not re.fullmatch("[a-f0-9]{64}", path.stem)
                    or path.is_symlink()
                    or not path.is_file()
                ):
                    continue
                stat = path.stat()
                entries.append(
                    {
                        "id": path.stem,
                        "bytes": stat.st_size,
                        "time": int(stat.st_mtime * 1000),
                    }
                )
            return sorted(
                entries, key=lambda item: (item["time"], item["id"]), reverse=True
            )
        comparing = action == "compare-copy"
        digest = (payload[:64] if comparing else payload).decode("ascii")
        steinel.require(re.fullmatch("[a-f0-9]{64}", digest))
        path = folder / (digest + ".lpcfg")
        steinel.require(not path.is_symlink() and path.is_file())
        with path.open("rb") as stream:
            blob = stream.read(lpcfg.LIMIT + 1)
        steinel.require(
            len(blob) <= lpcfg.LIMIT and hashlib.sha256(blob).hexdigest() == digest
        )
    saved, revision, _ = lpcfg.decode(blob, password)
    if comparing:
        current = payload[64:]
        steinel.require(0 < len(current) <= lpcfg.LIMIT)
        raw, selected, _ = (
            lpcfg.decode(current, password)
            if current.startswith(b"LPCF")
            else (current, None, [])
        )
        diff = editor.differences(saved, raw)
        return {
            "saved": revision,
            "selected": selected,
            "identical": saved == raw,
            "count": diff["count"] if diff else 0,
            "editable": len(diff["fields"]) if diff else 0,
        }
    return download(digest + ".lpcfg", blob)


def bindings(data):
    result = []
    for node in data["nodes"]:
        for element in node["elements"]:
            for model in element["models"]:
                code = model["modelId"].upper()
                steinel.require(re.fullmatch(r"[A-F0-9]{4}(?:[A-F0-9]{4})?", code))
                keys = model.get("bind", [])
                steinel.require(
                    isinstance(keys, list)
                    and all(type(k) is int and 0 <= k <= 4095 for k in keys)
                )
                uid = node.get("UUID", "").replace("-", "").lower()
                result.append(
                    {
                        "node": steinel.address(node["unicastAddress"]),
                        "uuid": uid if re.fullmatch("[a-f0-9]{32}", uid) else None,
                        "element": steinel.address(node["unicastAddress"])
                        + element["index"],
                        "model": code,
                        "keys": keys,
                    }
                )
    return result


def convert(action, password, body, rows):
    if body.startswith(b"LPCF"):
        raw, revision, optional = lpcfg.decode(body, password)
    else:
        raw, revision, optional = body, 1, []
    if re.fullmatch(r"leader-[0-9]{1,5}", action):
        return {
            "revision": revision,
            "view": steinel.preview_leader(raw, int(action[7:])),
        }
    data = steinel.parse(raw)
    if action == "preview":
        return {
            "revision": revision,
            "view": steinel.project(data),
            "editor": editor.model(raw, revision),
            "bindings": bindings(data),
            "canRehearse": os.getenv("LICHTPFAD_SIMULATOR") == "1"
            and revision > 1
            and any(
                tag == lpcfg.ORIGIN and payload.startswith(lpcfg.ORIGIN_PREFIX)
                for tag, payload in optional
            ),
            "differences": editor.differences(lpcfg.original(raw, optional), raw),
        }
    if action == "protect":
        return download(
            "lichtpfad.lpcfg", lpcfg.encode(raw, password, revision, optional)
        )
    if action == "updated" and rows:
        return download("steinel-updated-backup.json", steinel.updated(raw, rows))
    if action == "original":
        return download("steinel-backup.json", lpcfg.original(raw, optional))
    if action == "current":
        return download("steinel-draft.json", raw)
    if action == "diagnostics":
        view = steinel.project(data)
        return download(
            "diagnostics.json",
            json.dumps(
                {k: len(v) for k, v in view.items() if isinstance(v, list)}
            ).encode(),
        )
    raise HTTPException(404)


def fetch_cloud(credentials, path):
    headers = {
        "Device": credentials["device"],
        "X-Accept-Version": "2.4",
        "User-Agent": "A4.1-62",
        "Accept-Language": "en",
        "Accept-Encoding": "identity",
    }
    with (
        httpx.Client(timeout=60, trust_env=False, follow_redirects=False) as client,
        client.stream(
            "GET",
            "https://connectapp.steinel.de/api" + path,
            headers=headers,
            auth=(credentials["email"], credentials["password"]),
        ) as response,
    ):
        response.raise_for_status()
        raw = bytearray()
        for block in response.iter_bytes(65536):
            steinel.require(len(raw) + len(block) <= 16 * 1024 * 1024)
            raw.extend(block)
        return bytes(raw)


def cloud(action, password, body, path):
    with LOCK:
        if action == "logout":
            path.unlink(missing_ok=True)
            return {}
        if action == "login":
            values = json.loads(body)
            email, secret = values["email"], values["password"]
            steinel.require(
                isinstance(email, str)
                and email
                and ":" not in email
                and isinstance(secret, str)
                and secret
            )
            credentials = {
                "email": email,
                "password": secret,
                "device": "NMQ-C3-" + secrets.token_hex(6),
            }
            salt, nonce = os.urandom(16), os.urandom(12)
            encrypted = (
                salt
                + nonce
                + lpcfg.cipher(password, salt).encrypt(
                    nonce, json.dumps(credentials).encode(), b"cloud-v1"
                )
            )
        else:
            stored = path.read_bytes()
            credentials = json.loads(
                lpcfg.cipher(password, stored[:16]).decrypt(
                    stored[16:28], stored[28:], b"cloud-v1"
                )
            )
        if action == "network":
            network = body.decode()
            steinel.require(NETWORK.fullmatch(network))
            raw = fetch_cloud(credentials, "/project/network/" + network + "/backup")
            steinel.parse(raw)
            return download("steinel-backup.json", raw)
        steinel.require(action in ("login", "networks"))
        info = json.loads(fetch_cloud(credentials, QUERY))
        entries = [
            {"name": n["name"], "id": n["id"]}
            for n in info["networks"]["changed"]
            if NETWORK.fullmatch(n["id"]) and int(n["nodes"]) > 0
        ]
        if action == "login":
            steinel.require(entries)
            with tempfile.NamedTemporaryFile(
                dir=path.parent, delete_on_close=False
            ) as tmp:
                tmp.write(encrypted)
                tmp.flush()
                os.fsync(tmp.fileno())
                tmp.close()
                os.replace(tmp.name, path)
        return entries


async def handle(action, request: Request, directory, rows=None, peer=None):
    limit = (
        8192
        if action in ("login", "networks", "network", "logout")
        else lpcfg.LIMIT + 514
    )
    if action in ("roster", "roster-export") and peer:
        limit += 36
    if action == "stage-mesh" and peer:
        limit += 2
    if action == "compare-copy" and not peer:
        limit += 64
    if action == "revise" and not peer:
        limit += editor.MAX_PATCH + 4
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413)
        body.extend(chunk)
    try:
        size = struct.unpack_from("<H", body)[0]
        steinel.require(size <= 512 and size + 2 <= len(body))
        password = bytes(body[2 : size + 2])
        payload = bytes(body[size + 2 :])
        if peer:
            result = await run_in_threadpool(
                gateway_config.exchange,
                *peer,
                directory,
                action,
                payload,
                password,
                rows,
            )
            return (
                download(
                    "steinel-merged-backup.json"
                    if action == "merge"
                    else "lichtpfad.lpcfg",
                    result,
                )
                if isinstance(result, bytes)
                else result
            )
        if action == "rehearse" and os.getenv("LICHTPFAD_SIMULATOR") == "1":
            import simulator

            return await run_in_threadpool(simulator.rehearse, payload, password)
        if action == "revise":
            draft = await run_in_threadpool(editor.revise, directory, password, payload)
            return download("lichtpfad-draft.lpcfg", draft)
        if action in ("history", "recall", "compare-copy"):
            return await run_in_threadpool(
                history, directory, action, password, payload
            )
        if action in ("login", "networks", "network", "logout"):
            return await run_in_threadpool(
                cloud, action, password, payload, directory / "cloud.enc"
            )
        steinel.require(len(payload) <= lpcfg.LIMIT)
        return await run_in_threadpool(convert, action, password, payload, rows)
    except httpx.HTTPError:
        raise HTTPException(
            502, "Gateway request failed" if peer else "Cloud request failed"
        ) from None
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OverflowError,
        RecursionError,
        struct.error,
        InvalidTag,
        OSError,
        EOFError,
        zlib.error,
    ):
        raise HTTPException(422, "Invalid request, backup or password") from None
