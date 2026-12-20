"""Ingress-only gateway inventory. Manual options and Home Assistant discovery."""

import asyncio
import hashlib
import itertools
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import struct
import threading
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID

import httpx
from cryptography.exceptions import InvalidTag
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from websockets.exceptions import WebSocketException

import administration
import dfu
import discovery
import gateway_config
import journal
import live_reference
import lpcfg
import mesh_setup
import portable
import profile_runtime
import recovery
import steinel
import vendor_codec
import vendor_simulation
from bluez_probe import local_adapters

DATA = Path("/data")
LAB = os.environ.get("LICHTPFAD_ISOLATED_LAB") == "1"
LIVE_READONLY = os.environ.get("LICHTPFAD_LIVE_READONLY") == "1"


@asynccontextmanager
async def lifespan(app):
    if LIVE_READONLY:
        yield
        return
    stop = threading.Event()
    worker = threading.Thread(target=schedule, args=(stop,), daemon=True)
    workers = [worker]
    if token := os.getenv("SUPERVISOR_TOKEN"):
        workers.append(
            threading.Thread(target=watch_gateways, args=(stop, token), daemon=True)
        )
    for task in workers:
        task.start()
    try:
        yield
    finally:
        stop.set()
        for task in workers:
            await asyncio.to_thread(task.join, 5)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, error: RequestValidationError):
    # FastAPI includes the submitted values, potentially including pairing keys.
    return Response(status_code=422)


def review_key(user, token):
    return hashlib.sha256(json.dumps([user, token]).encode()).hexdigest()


@app.middleware("http")
async def ingress(request: Request, call_next):
    ingress_ip = "172.30.32.18" if LIVE_READONLY else "172.30.32.2"
    if not request.client or request.client.host != ingress_ip:
        return Response(status_code=403)
    if LIVE_READONLY and request.method != "GET":
        return Response(status_code=403)
    if request.method == "GET" and "/snapshot/" not in request.url.path:
        return await authorized(request, call_next)
    status = 500
    try:
        response = await authorized(request, call_next)
        status = response.status_code
        return response
    finally:
        user = request.headers.getlist("x-remote-user-id")
        actor = (
            hashlib.sha256(user[0].encode()).hexdigest()[:16]
            if len(user) == 1 and user[0]
            else "-"
        )
        route = getattr(request.scope.get("route"), "path", "denied")
        await asyncio.to_thread(
            record_access, actor, getattr(request.state, "role", "-"), route, status
        )


def record_access(actor, role, route, status):
    with database() as db:
        db.execute(
            "INSERT INTO audit(actor,role,route,status) VALUES(?,?,?,?)",
            (actor, role, route, status),
        )
        db.execute("DELETE FROM audit WHERE id <= (SELECT max(id) FROM audit)-500")


@app.get("/api/{index}/audit")
def audit(index: int, request: Request):
    if request.state.role != "admin":
        raise HTTPException(403)
    with database() as db:
        return [
            list(row)
            for row in db.execute(
                "SELECT created,actor,role,route,status FROM audit ORDER BY id DESC LIMIT 500"
            )
        ]


async def authorized(request, call_next):
    if request.method != "GET" and request.headers.get("x-steinel") != "1":
        return Response(status_code=403)
    path = DATA / "options.json"
    options = json.loads(path.read_text()) if path.exists() else {}
    if len(request.headers.getlist("x-remote-user-id")) > 1:
        return Response(status_code=403)
    request.state.role = administration.role(
        options, request.headers.get("x-remote-user-id", "")
    )
    if request.state.role != "admin" and (
        "/snapshot/" in request.url.path
        or request.method != "GET"
        and not (
            request.state.role == "operator"
            and (
                request.url.path
                in {
                    "/api/simulation/vendor/preview",
                    "/api/simulation/vendor/confirm",
                    "/api/simulation/vendor/restore",
                }
                or re.fullmatch(
                    r"/api/[0-9]+/(read|(?:lc|vendor)/[0-9]+/[0-9]+|journal|scan(?:/retry)?|profile-review|profile-confirm|preview|confirm/[a-zA-Z0-9_-]+)",
                    request.url.path,
                )
            )
        )
    ):
        return Response(status_code=403)
    response = await call_next(request)
    if LIVE_READONLY:
        response.headers["X-Lichtpfad-Read-Only"] = "1"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; base-uri 'none'; object-src 'none'; form-action 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:"
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Lichtpfad-Role"] = request.state.role
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@contextmanager
def database():
    db = sqlite3.connect(DATA / "manager.sqlite")
    try:
        with db:
            if db.execute("pragma user_version").fetchone()[0] == 0:
                db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS projects(name TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS networks(id TEXT PRIMARY KEY,project TEXT,name TEXT);
                CREATE TABLE IF NOT EXISTS devices(net TEXT,node INTEGER,actual TEXT,source TEXT,PRIMARY KEY(net,node));
                CREATE TABLE IF NOT EXISTS elements(net TEXT,node INTEGER,address INTEGER,PRIMARY KEY(net,node,address));
                CREATE TABLE IF NOT EXISTS models(net TEXT,address INTEGER,company INTEGER,model INTEGER,app_key INTEGER,PRIMARY KEY(net,address,company,model));
                CREATE TABLE IF NOT EXISTS sensors(net TEXT,node INTEGER,address INTEGER,property INTEGER,actual TEXT,PRIMARY KEY(net,node,address,property));
                CREATE TABLE IF NOT EXISTS groups(net TEXT,address INTEGER,name TEXT,PRIMARY KEY(net,address));
                CREATE TABLE IF NOT EXISTS neighbors(net TEXT,origin INTEGER,target INTEGER,PRIMARY KEY(net,origin,target));
                CREATE TABLE IF NOT EXISTS profiles(net TEXT,name TEXT,desired TEXT,PRIMARY KEY(net,name));
                CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY,net TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,action TEXT,result TEXT);
                PRAGMA user_version=1;
                COMMIT;
                """)
            if db.execute("pragma user_version").fetchone()[0] == 1:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS products(company INTEGER,product INTEGER,hardware TEXT,name TEXT,version TEXT,updated TEXT DEFAULT CURRENT_TIMESTAMP)"
                )
                db.execute("PRAGMA user_version=2")
            if db.execute("pragma user_version").fetchone()[0] == 2:
                db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
                CREATE TABLE IF NOT EXISTS releases(data TEXT PRIMARY KEY,active INTEGER,first_seen TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS notices(id TEXT PRIMARY KEY,version TEXT);
                CREATE TABLE IF NOT EXISTS checks(id INTEGER PRIMARY KEY,net TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,catalog_ok INTEGER,gateway_ok INTEGER,result TEXT);
                PRAGMA user_version=3;
                COMMIT;
                """)
            if db.execute("pragma user_version").fetchone()[0] != 3:
                raise HTTPException(503)
            db.execute(
                "CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP, actor TEXT, role TEXT, route TEXT, status INTEGER)"
            )
            yield db
    finally:
        db.close()


managed = None


def manual_gateways():
    return json.loads((DATA / "options.json").read_text())["gateways"]


def watch_gateways(stop, token):
    global managed
    while not stop.is_set():
        try:
            with database() as db:
                bound = discovery.bindings(db)
            try:
                found = discovery.discover(token, bound)
            except discovery.DISCOVERY_ERRORS:
                # Do not keep a previous authorization on an incomplete exchange.
                logging.getLogger(__name__).warning(
                    "Home Assistant discovery unavailable"
                )
                found = {}
            with database() as db:
                updated = discovery.merge(db, manual_gateways(), found)
            managed = updated
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            sqlite3.Error,
            WebSocketException,
        ):
            managed = None
            # Protocol errors can contain credentials. Never include a payload in logs.
            logging.getLogger(__name__).warning("Home Assistant discovery unavailable")
        stop.wait(45)


def gateways():
    items = managed if managed is not None and not LIVE_READONLY else manual_gateways()

    if not DATA.exists() or LIVE_READONLY:
        return items
    with database() as db:
        return [
            administration.apply(
                db,
                DATA,
                item,
                item.get("net")
                or json.dumps([item["project"], item["network"], item["host"]]),
            )
            for item in items
        ]


def gateway(index):
    options = gateways()
    if not 0 <= index < len(options):
        raise HTTPException(404)
    item = options[index]
    if not item["host"] and "net" in item:
        raise HTTPException(503, "Gateway offline or access revoked")
    if not discovery.private(item["host"]):
        raise HTTPException(422)
    return item, item.get("net") or json.dumps(
        [item["project"], item["network"], item["host"]]
    )


def fetch(item, path, values=None):
    if LIVE_READONLY and values is not None:
        raise HTTPException(403)
    try:
        with gateway_config.client_connection(item, 8) as client:
            response = (
                client.get(path) if values is None else client.post(path, params=values)
            )
            if values is None and path.startswith("/api/backup?"):
                for _ in range(10):
                    if response.status_code != 409:
                        break
                    time.sleep(0.5)
                    response = client.get(path)
            response.raise_for_status()
            return response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Gateway request failed") from None


@app.post("/api/portable/gateway/{index}/{action}")
async def gateway_archive(
    index: int, action: str, request: Request, transaction: int | None = None
):
    item, net = gateway(index)
    rows = (
        transaction_rows(net, transaction, allow_journal=action in ("compare", "merge"))
        if transaction is not None
        else []
    )
    return await portable.handle(action, request, DATA, rows, peer=(item, net))


@app.post("/api/portable/{action}")
async def portable_backup(action: str, request: Request):
    return await portable.handle(action, request, DATA)


@app.post("/api/portable/updated/{index}/{transaction}")
async def updated_backup(index: int, transaction: int, request: Request):
    _, net = gateway(index)
    return await portable.handle(
        "updated", request, DATA, transaction_rows(net, transaction)
    )


def transaction_rows(net, transaction, *, allow_journal=False):
    with database() as db:
        record = db.execute(
            "SELECT result FROM transactions WHERE net=? AND id=? AND (action='finished' OR (? AND action LIKE 'journal/%'))",
            (net, transaction, allow_journal),
        ).fetchone()
    if not record:
        raise HTTPException(404)
    return json.loads(record[0])


@app.get("/api/projects")
def projects():
    result = [{"project": g["project"], "network": g["network"]} for g in gateways()]
    if LIVE_READONLY and len(result) == 1 and (DATA / "reference.json").is_file():
        result[0]["reference"] = True
    return result


@app.get("/api/{index}/areas")
def area_snapshot(index: int):
    path = DATA / "reference.json"
    if not LIVE_READONLY or index != 0 or not path.is_file():
        raise HTTPException(404)
    item, _ = gateway(index)
    plan = json.loads(path.read_text())
    devices = fetch(item, "/api/v2/devices")["nodes"]
    status = fetch(item, "/api/v2/config/status")
    return {
        "devices": devices,
        "reference": live_reference.match(plan, status, devices),
    }


@app.get("/api/{index}/devices")
def inventory(index: int):
    item, net = gateway(index)
    devices = fetch(item, "/api/v2/devices")["nodes"]
    with database() as db:
        db.execute("INSERT OR IGNORE INTO projects VALUES(?)", (item["project"],))
        db.execute(
            "INSERT OR REPLACE INTO networks VALUES(?,?,?)",
            (net, item["project"], item["network"]),
        )
        for table in ("devices", "elements", "models", "sensors"):
            db.execute(f"DELETE FROM {table} WHERE net=?", (net,))
        for device in devices:
            node = device["address"]
            db.execute(
                "INSERT INTO devices VALUES(?,?,?,?)",
                (net, node, json.dumps(device), "gateway"),
            )
            for address in range(node, node + device["elements"]):
                db.execute("INSERT INTO elements VALUES(?,?,?)", (net, node, address))
            for model in device.get("models", []):
                db.execute(
                    "INSERT INTO models VALUES(?,?,?,?,?)",
                    (
                        net,
                        model["element"],
                        model["company"] or 0,
                        model["model"],
                        model["imported_app_key"],
                    ),
                )
            for sensor in device["sensors"]:
                db.execute(
                    "INSERT INTO sensors VALUES(?,?,?,?,?)",
                    (
                        net,
                        node,
                        sensor["address"],
                        sensor["property"],
                        json.dumps(sensor),
                    ),
                )
    return devices


class Profile(BaseModel, extra="forbid"):
    name: str = Field(min_length=1, max_length=64)
    threshold: int = Field(ge=0, le=0xFFFFFE)
    run_time: int = Field(ge=0, le=0xFFFFFE)


class Neighbor(BaseModel, extra="forbid"):
    origin: int = Field(ge=0xC000, le=0xFEFF)
    target: int = Field(ge=0xC000, le=0xFEFF)


class Configuration(BaseModel, extra="forbid"):
    profiles: list[Profile] = Field(max_length=128)
    neighbors: list[Neighbor] = Field(max_length=240)


@app.get("/api/{index}/configuration")
def configuration(index: int):
    _, net = gateway(index)
    with database() as db:
        return {
            "profiles": [
                json.loads(s)
                for (s,) in db.execute(
                    "SELECT desired FROM profiles WHERE net=?", (net,)
                )
            ],
            "neighbors": [
                {"origin": a, "target": b}
                for a, b in db.execute(
                    "SELECT origin,target FROM neighbors WHERE net=?", (net,)
                )
            ],
        }


@app.post("/api/{index}/configuration")
def save(index: int, values: Configuration):
    _, net = gateway(index)
    if any(n.origin == n.target for n in values.neighbors):
        raise HTTPException(422)
    with database() as db:
        db.execute("DELETE FROM profiles WHERE net=?", (net,))
        db.execute("DELETE FROM neighbors WHERE net=?", (net,))
        try:
            db.executemany(
                "INSERT INTO profiles VALUES(?,?,?)",
                [(net, p.name, p.model_dump_json()) for p in values.profiles],
            )
            db.executemany(
                "INSERT INTO neighbors VALUES(?,?,?)",
                [(net, n.origin, n.target) for n in values.neighbors],
            )
        except sqlite3.IntegrityError:
            raise HTTPException(409) from None
        db.execute(
            "INSERT INTO transactions(net,action,result) VALUES(?,?,?)",
            (net, "local configuration", "saved"),
        )
    return values


@app.post("/api/{index}/read")
def read(index: int, address: int, property: int, standard: bool = False):
    item, net = gateway(index)
    result = fetch(
        item,
        "/api/v2/properties/read",
        {
            "address": address,
            "property": property,
            "model": "1310" if standard else "1001" if property else "1003",
        },
    )
    with database() as db:
        db.execute(
            "INSERT INTO transactions(net,action,result) VALUES(?,?,?)",
            (net, "read", json.dumps(result)),
        )
    return result


class Commission(BaseModel, extra="forbid"):
    action: Literal["create", "provision", "resume"]
    confirm: str = Field(min_length=1, max_length=32)


@app.post("/api/{index}/commission")
def commission(index: int, command: Commission):
    if not LAB:
        raise HTTPException(409, "Isolated lab required")
    item, net = gateway(index)
    state = fetch(item, "/api/v2/commission")
    if command.action == "create":
        allowed = state["mode"] == "empty" and command.confirm == "CREATE_LOCAL_NETWORK"
    elif command.action == "resume":
        allowed = state["mode"] == "local" and state.get("pending") == command.confirm
    else:
        allowed = (
            state["mode"] == "local"
            and not state.get("pending")
            and any(c["uuid"] == command.confirm for c in state["candidates"])
        )
    if not allowed:
        raise HTTPException(409)
    result = fetch(item, "/api/v2/commission", command.model_dump())
    with database() as db:
        db.execute(
            "INSERT INTO transactions(net,action,result) VALUES(?,?,?)",
            (net, command.action, "submitted"),
        )
    return result


class Change(BaseModel, extra="forbid"):
    addresses: list[int] = Field(min_length=1, max_length=16)
    field: Literal["threshold", "run_time"] | int
    value: int = Field(ge=0, le=0xFFFFFE)


def lc_maximum(field):
    if 43 <= field <= 45 or 54 <= field <= 60:
        return 0xFFFFFE
    if 46 <= field <= 48:
        return 65535
    if field == 49:
        return 200
    raise HTTPException(422)


def lc_job(item, element, field, write=None, *, vendor=False):
    if vendor and (write or not (1 <= field <= 35 or 39 <= field <= 55)):
        raise HTTPException(422)
    model = "1001" if vendor else "1310"
    command = {"model": model, "address": element, "property": field}
    if write:
        command.update(write)
    route = "/api/v2/lc/apply" if write else "/api/v2/properties/read"
    job = fetch(item, route, command)
    for _ in range(25):
        time.sleep(0.5)
        status = fetch(item, "/api/v2/jobs")
        if (
            status["id"] != job["id"]
            or status["address"] != element
            or status["model"] != model
            or status["property"] != field
        ):
            raise HTTPException(409)
        if status["state"] in ("sent", "queued"):
            continue
        if status["state"] != "value":
            raise HTTPException(409)
        try:
            raw = bytes.fromhex(status["raw"])
        except (ValueError, TypeError):
            raise HTTPException(502) from None
        if vendor:
            if not 1 <= len(raw) <= 32:
                raise HTTPException(409)
            return raw.hex(), status["id"]
        if 50 <= field <= 53 and not write:
            if len(raw) != 4:
                raise HTTPException(409)
            coefficient = struct.unpack("<f", raw)[0]
            if not math.isfinite(coefficient):
                raise HTTPException(409)
            return coefficient, status["id"]
        maximum = lc_maximum(field)
        value = int.from_bytes(raw, "little")
        if value > maximum or len(raw) != (maximum.bit_length() + 7) // 8:
            raise HTTPException(409)
        return value, status["id"]
    raise HTTPException(504)


def bound(model):
    live = model.get("live_bound")
    return live is True or (live is None and model.get("imported_app_key") is not None)


def lc_device(device, field, item):
    targets = [
        m["element"]
        for m in device["models"]
        if m["company"] is None and m["model"] == 0x1310 and bound(m)
    ]
    if len(targets) != 1:
        raise HTTPException(409)
    device["import_bound"] = any(
        m["element"] == targets[0]
        and m["company"] is None
        and m["model"] == 0x1310
        and m.get("imported_app_key") is not None
        for m in device["models"]
    )
    device["element"] = targets[0]
    device[field], device["proof"] = lc_job(item, targets[0], field)
    return device


def observed(item, address, field):
    device = next(
        (d for d in fetch(item, "/api/v2/devices")["nodes"] if d["address"] == address),
        None,
    )
    check_observation(device, field)
    if isinstance(field, int):
        return lc_device(device, field, item)
    return device


def check_observation(device, field):
    mask = 8 if field == "threshold" else 16
    if (
        not device
        or not all(device.get(k) for k in ("verified", "available", "selected", "uuid"))
        or (isinstance(field, str) and not device["functions"] & mask)
        or device["pending_controls"]
    ):
        raise HTTPException(409)
    if isinstance(field, int):
        return
    seen = device.get(field + "_seen_ms")
    if (
        type(seen) is not int
        or seen <= 0
        or type(device.get(field)) is not int
        or not 0 <= device["uptime_ms"] - seen < min(180000, device["stale_after_ms"])
        or not 0 <= device[field] <= 0xFFFFFE
    ):
        raise HTTPException(409)


@app.post("/api/{index}/lc/{address}/{field}")
def inspect_lc(index: int, address: int, field: int):
    item, net = gateway(index)
    if not 43 <= field <= 60:
        raise HTTPException(422)
    if not write_lock.acquire(blocking=False):
        raise HTTPException(409)
    try:
        device = observed(item, address, field)
        return sample(net, device, field, device[field], "lc")
    finally:
        write_lock.release()


def sample(net, device, field, actual, model):
    key = f"{model}/{net}/{device['uuid']}/{device['element']}/{field}"
    with database() as db:
        previous = db.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
        target = db.execute(
            "SELECT value FROM settings WHERE key=?", ("target/" + key,)
        ).fetchone()
        db.execute(
            "INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(actual))
        )
    desired = json.loads(target[0]) if target else None
    return {
        "uuid": device["uuid"],
        "element": device["element"],
        "actual": actual,
        "previous": json.loads(previous[0]) if previous else None,
        "target": desired,
        "drift": desired is not None and actual != desired,
    }


class Baseline(BaseModel, extra="forbid"):
    uuid: str = Field(min_length=1, max_length=64, pattern="^[a-zA-Z0-9-]+$")
    element: int = Field(ge=1, le=32767)
    actual: int | float | str


@app.post("/api/{index}/baseline/{model}/{field}")
def pin(index: int, model: Literal["lc", "vendor"], field: int, values: Baseline):
    _, net = gateway(index)
    key = f"{model}/{net}/{values.uuid}/{values.element}/{field}"
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if not row or json.loads(row[0]) != values.actual:
            raise HTTPException(409)
        db.execute(
            "INSERT OR REPLACE INTO settings VALUES(?,?)", ("target/" + key, row[0])
        )
    return {"target": json.loads(row[0])}


@app.post("/api/{index}/vendor/{address}/{field}")
def vendor_read(index: int, address: int, field: int):
    item, net = gateway(index)
    if not write_lock.acquire(blocking=False):
        raise HTTPException(409)
    try:
        device = next(
            (
                d
                for d in fetch(item, "/api/v2/devices")["nodes"]
                if d["address"] == address
            ),
            None,
        )
        check_observation(device, field)
        targets = [
            m["element"]
            for m in device["models"]
            if m["company"] == 0x0563 and m["model"] == 0x1001 and bound(m)
        ]
        if len(targets) != 1:
            raise HTTPException(409)
        raw, _ = lc_job(item, targets[0], field, vendor=True)
        return sample(net, device | {"element": targets[0]}, field, raw, "vendor")
    finally:
        write_lock.release()


@app.get("/api/{index}/links")
def links(index: int):
    item, _ = gateway(index)
    mesh = fetch(item, "/api/v2/topology")
    return administration.neighbor_steps(mesh, configuration(index)["neighbors"])


@app.post("/api/{index}/preview")
def preview(index: int, change: Change, request: Request):
    item, net = gateway(index)
    if len(set(change.addresses)) != len(change.addresses):
        raise HTTPException(422)
    rows = []
    if isinstance(change.field, int) and change.value > lc_maximum(change.field):
        raise HTTPException(422)
    for address in change.addresses:
        if rows and isinstance(change.field, int):
            time.sleep(5)
        device = observed(item, address, change.field)
        rows.append(
            {
                "address": address,
                "uuid": device["uuid"],
                "field": change.field,
                "element": device.get("element"),
                "before": device[change.field],
                "desired": change.value,
                "state": "preview",
            }
        )
    token = secrets.token_urlsafe(24)
    with database() as db:
        db.execute(
            "INSERT INTO transactions(net,action,result) VALUES(?,?,?)",
            (
                net,
                "preview/"
                + review_key(request.headers.get("x-remote-user-id", ""), token),
                json.dumps(rows),
            ),
        )
    return {"token": token, "rows": rows}


write_lock = threading.Lock()


class RestoreBatch(BaseModel, extra="forbid"):
    address: int = Field(ge=1, le=32767)
    uuid: str = Field(pattern="^[a-f0-9]{32}$")
    element: int = Field(ge=1, le=32767)
    fields: list[int] = Field(min_length=1, max_length=14)


def baseline_pair(db, net, row):
    key = f"lc/{net}/{row['uuid']}/{row['element']}/{row['field']}"
    data = dict(
        db.execute(
            "SELECT key,value FROM settings WHERE key IN (?,?)", (key, "target/" + key)
        )
    )
    if len(data) != 2:
        raise HTTPException(409)
    return json.loads(data[key]), json.loads(data["target/" + key])


def restore_key(request, token):
    return "restore/" + review_key(request.headers.get("x-remote-user-id", ""), token)


@app.post("/api/{index}/restore-plan")
def restore_plan(index: int, plan: RestoreBatch, request: Request):
    item, net = gateway(index)
    nodes = fetch(item, "/api/v2/devices")["nodes"]
    device = next((d for d in nodes if d["address"] == plan.address), None)
    check_observation(device, 43)
    if device["uuid"] != plan.uuid or len(set(plan.fields)) != len(plan.fields):
        raise HTTPException(409)
    targets = [
        m["element"]
        for m in device["models"]
        if m["company"] is None
        and m["model"] == 0x1310
        and m.get("imported_app_key") is not None
        and bound(m)
    ]
    if targets != [plan.element]:
        raise HTTPException(409)
    rows = []
    token = secrets.token_urlsafe(24)
    with database() as db:
        for field in plan.fields:
            maximum = lc_maximum(field)
            row = {
                "address": plan.address,
                "uuid": plan.uuid,
                "element": plan.element,
                "field": field,
                "uptime": device["uptime_ms"],
                "state": "preview",
            }
            before, target = baseline_pair(db, net, row)
            if before == target or not all(
                type(v) is int and 0 <= v <= maximum for v in (before, target)
            ):
                raise HTTPException(409)
            rows.append(row | {"before": before, "desired": target})
        db.execute(
            "INSERT INTO transactions(net,action,result) VALUES(?,?,?)",
            (net, restore_key(request, token), json.dumps(rows)),
        )
    return {"token": token, "rows": rows}


@app.post("/api/{index}/restore-step/{token}")
def restore_step(index: int, token: str, request: Request):
    item, net = gateway(index)
    if not write_lock.acquire(blocking=False):
        raise HTTPException(409)
    try:
        with database() as db:
            result = db.execute(
                """UPDATE transactions SET action='restore-running',created=CURRENT_TIMESTAMP
                WHERE net=? AND action=? AND created>datetime('now','-60 seconds')
                RETURNING id,result""",
                (net, restore_key(request, token)),
            ).fetchone()
            if not result:
                raise HTTPException(409)
        rows = json.loads(result[1])
        row = next(r for r in rows if r["state"] == "preview")
        try:
            row["state"] = execute(
                item, row, deadline=time.monotonic() + 45, restore_net=net
            )
        except (HTTPException, OSError, KeyError, ValueError):
            row["state"] = "unconfirmed"
        ok = row["state"] == "confirmed"
        more = ok and any(r["state"] == "preview" for r in rows)
        next_token = secrets.token_urlsafe(24) if more else None
        if not ok:
            for r in rows:
                if r["state"] == "preview":
                    r["state"] = "interrupted"
        with database() as db:
            db.execute(
                "UPDATE transactions SET created=CURRENT_TIMESTAMP,action=?,result=? WHERE id=?",
                (
                    restore_key(request, next_token) if more else "finished",
                    json.dumps(rows),
                    result[0],
                ),
            )
        return {"token": next_token, "row": row}
    finally:
        write_lock.release()


def execute(item, row, *, deadline=None, restore_net=None):
    field, address = row["field"], row["address"]
    if isinstance(field, int):
        time.sleep(5)
    current = observed(item, address, field).copy()
    if deadline is not None and (
        time.monotonic() >= deadline or current["uptime_ms"] < row["uptime"]
    ):
        return "interrupted"
    if current["uuid"] != row["uuid"] or current[field] != row["before"]:
        return "changed"
    if current[field] == row["desired"]:
        return "unchanged"
    if isinstance(field, int):
        if current["element"] != row["element"] or current.get("import_bound") is False:
            return "changed"
        if restore_net is not None:
            with database() as db:
                if baseline_pair(db, restore_net, row) != (
                    row["before"],
                    row["desired"],
                ):
                    return "changed"
        row["actual"], _ = lc_job(
            item,
            current["element"],
            field,
            {
                "confirm": current["proof"],
                "value": row["desired"],
                "before": row["before"],
            },
        )
        return "confirmed" if row["actual"] == row["desired"] else "unconfirmed"
    fetch(
        item,
        "/steinel/node",
        {"address": address, "command": field, "value": row["desired"]},
    )
    for _ in range(10):
        time.sleep(1)
        try:
            actual = observed(item, address, field)
        except HTTPException:
            continue
        if actual["uuid"] != row["uuid"] or actual["uptime_ms"] < current["uptime_ms"]:
            return "interrupted"
        if actual[field + "_seen_ms"] > current["uptime_ms"]:
            row["actual"] = actual[field]
            if actual[field] == row["desired"]:
                return "confirmed"
    return "unconfirmed"


@app.post("/api/{index}/confirm/{token}")
def confirm(index: int, token: str, request: Request):
    item, net = gateway(index)
    if not write_lock.acquire(blocking=False):
        raise HTTPException(409)
    try:
        with database() as db:
            record = db.execute(
                """UPDATE transactions SET action='applying'
                WHERE net=? AND action=? AND created>datetime('now','-60 seconds')
                RETURNING id,result""",
                (
                    net,
                    "preview/"
                    + review_key(request.headers.get("x-remote-user-id", ""), token),
                ),
            ).fetchone()
            if not record:
                raise HTTPException(409)
        rows = json.loads(record[1])
        for row in rows:
            try:
                row["state"] = execute(item, row)
            except HTTPException:
                row["state"] = "unconfirmed"
            with database() as db:
                db.execute(
                    "UPDATE transactions SET result=? WHERE id=?",
                    (json.dumps(rows), record[0]),
                )
        with database() as db:
            db.execute(
                "UPDATE transactions SET action='finished' WHERE id=?", (record[0],)
            )
        return rows
    finally:
        write_lock.release()


# Keep at most one comparison per gateway. Neither passphrase nor archive
# is retained here. Confirming one field invalidates the entire comparison.
PROFILE_REVIEWS = {}


def profile_archive(item):
    with gateway_config.client_connection(item) as client:
        status = gateway_config.request(client, "status")
        if status.get("archiveOnly") or status["phase"] != 0 or not status["bytes"]:
            raise HTTPException(409, "No idle archive")
        blob = gateway_config.export(client)
        if len(blob) != status["bytes"]:
            raise HTTPException(409)
        return blob, (
            status["device"],
            status["network"],
            status["revision"],
            hashlib.sha256(blob).digest(),
        )


def profile_review(item, net, secret, user):
    with gateway_config.LOCK:
        PROFILE_REVIEWS.pop(net, None)
        blob, origin = profile_archive(item)
        raw, revision, _ = lpcfg.decode(blob, secret)
        data = steinel.parse(raw)
        if revision != origin[2] or UUID(data["meshUUID"]).hex != origin[1]:
            raise HTTPException(409)
        gateway_config.area_plan(data)
        products = profile_runtime.resolve(data)
        devices = steinel.indexed(fetch(item, "/api/v2/devices")["nodes"], "address")
        rows = []
        actions = {}
        for address, (uid, values, name, _) in products.items():
            target = dict(zip(profile_runtime.FIELDS, values, strict=True))
            node = devices.get(address)
            if not node or UUID(node["uuid"]).bytes != uid:
                raise HTTPException(409, "Product identity mismatch")
            for field, desired in (
                ("threshold", target["lux"] * 100),
                ("run_time", target["seconds"] * 1000),
            ):
                view = {
                    "address": address,
                    "name": name,
                    "source": target["source"],
                    "scene": target["scene"],
                    "field": field,
                    "desired": desired,
                }
                rows.append(view)
                try:
                    check_observation(node, field)
                except HTTPException:
                    view["state"] = "unavailable"
                    continue
                view["before"] = node[field]
                view["state"] = "equal" if node[field] == desired else "different"
                if view["state"] == "different" and item.get("profile_writes") is True:
                    token = secrets.token_urlsafe(24)
                    actions[review_key(user, token)] = {
                        **view,
                        "uuid": node["uuid"],
                        "uptime": node["uptime_ms"],
                    }
                    view["token"] = token
        if actions:
            PROFILE_REVIEWS[net] = (time.monotonic() + 60, origin, actions)
        return {"revision": str(revision), "rows": rows}


@app.post("/api/{index}/profile-review")
async def review_profiles(index: int, request: Request):
    if LIVE_READONLY:
        raise HTTPException(403)
    item, net = gateway(index)
    secret = bytearray()
    async for part in request.stream():
        if len(secret) + len(part) > 512:
            raise HTTPException(413)
        secret.extend(part)
    try:
        return await asyncio.to_thread(
            profile_review,
            item,
            net,
            bytes(secret),
            request.headers.get("x-remote-user-id", ""),
        )
    except httpx.HTTPError:
        raise HTTPException(502, "Gateway request failed") from None
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        raise HTTPException(422, "Invalid profile or archive") from None


class ProfileApproval(BaseModel, extra="forbid"):
    token: str = Field(min_length=32, max_length=32)


@app.post("/api/{index}/profile-confirm")
def confirm_profile(index: int, approval: ProfileApproval, request: Request):
    proof = review_key(request.headers.get("x-remote-user-id", ""), approval.token)
    item, net = gateway(index)
    if LIVE_READONLY or item.get("profile_writes") is not True:
        raise HTTPException(403)
    if not write_lock.acquire(blocking=False):
        raise HTTPException(409)
    try:
        with gateway_config.LOCK:
            review = PROFILE_REVIEWS.get(net)
            if not review or proof not in review[2]:
                raise HTTPException(409)
            deadline, origin, actions = PROFILE_REVIEWS.pop(net)
            if time.monotonic() >= deadline or profile_archive(item)[1] != origin:
                raise HTTPException(409)
            row = actions[proof]
            row["revision"] = str(origin[2])
            row["state"] = "applying"
            with database() as db:
                tx = db.execute(
                    "INSERT INTO transactions(net,action,result) VALUES(?,?,?)",
                    (net, "applying", json.dumps([row])),
                ).lastrowid
            try:
                row["state"] = execute(item, row, deadline=deadline)
            except (HTTPException, KeyError, ValueError, TypeError):
                row["state"] = "unconfirmed"
            with database() as db:
                db.execute(
                    "UPDATE transactions SET action='finished',result=? WHERE id=?",
                    (json.dumps([row]), tx),
                )
            return {"id": tx, "state": row["state"], "actual": row.get("actual")}
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "Gateway verification failed") from None
    finally:
        write_lock.release()


@app.get("/api/{index}/history")
def history(index: int):
    _, net = gateway(index)
    with database() as db:
        entries = []
        for tx, stamp, action, result in db.execute(
            """
            SELECT id,created,
                CASE
                    WHEN action LIKE 'restore/%' AND created<=datetime('now','-60 seconds') THEN 'interrupted'
                    WHEN action='restore-running' AND created<=datetime('now','-5 minutes') THEN 'unconfirmed'
                    WHEN action LIKE 'restore/%' OR action='restore-running' THEN 'applying'
                    ELSE action
                END,result
            FROM transactions
            WHERE net=? AND (action IN ('applying','finished','restore-running')
                OR (action LIKE 'restore/%' AND result LIKE '%confirmed%'))
            ORDER BY id DESC LIMIT 20
            """,
            (net,),
        ):
            rows = json.loads(result)
            if action in ("interrupted", "unconfirmed"):
                for r in rows:
                    if r["state"] == "preview":
                        r["state"] = action
            entries.append({"id": tx, "time": stamp, "action": action, "rows": rows})
        return entries


def version_key(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", value
    ):
        return None
    return tuple(map(int, value.split(".")))


def releases(payload):
    if payload.get("full") is not True:
        raise ValueError("Incomplete catalog")
    products = {p["id"]: p for p in payload["products"]["changed"] if p.get("btMesh")}
    images = {f["id"]: f for f in payload["firmwares"]["changed"]}
    rows = []
    for link in payload["productFirmwares"]["changed"]:
        p = products.get(link["productId"])
        if not p:
            continue
        f = images[link["firmwareId"]]
        version = ".".join(
            str(f[k]) for k in ("majorVersion", "minorVersion", "patchVersion")
        )
        if not version_key(version):
            raise ValueError("Invalid version")
        rows.append(
            {
                "company": int(p["companyIdentifier"]),
                "product": int(p["productIdentifier"]),
                "hardware": str(p["hwVersion"]),
                "name": str(p["name"]),
                "version": version,
                "bootloader": f.get("bootloaderVersion"),
                "minimum": f.get("minVersions"),
                "target": f.get("targetId"),
                "dfu": f.get("useDfu") is True,
                "security": f.get("securityUpdate"),
                "mandatory": f.get("forceUpdate"),
                "reset": f.get("causesReset"),
                "notes": str(f.get("changelog") or "")[:2048],
            }
        )
    if not rows:
        raise ValueError("Empty catalog")
    return rows


def catalog_rows(payload):
    return [
        tuple(r[k] for k in ("company", "product", "hardware", "name", "version"))
        for r in releases(payload)
    ]


def download_catalog():
    with httpx.Client(timeout=20, trust_env=False) as client:
        response = client.get(
            "https://connectapp.steinel.de/api/changes",
            params={
                "force_full_personal_sync": "false",
                "force_full_translation_sync": "false",
            },
            headers={"Accept-Language": "de"},
        )
        response.raise_for_status()
        return releases(response.json())


def update_cache():
    try:
        rows = download_catalog()
    except (
        httpx.HTTPError,
        TypeError,
        KeyError,
        ValueError,
        AttributeError,
        OverflowError,
    ):
        return False
    if any(
        not (0 <= r["company"] <= 65535 and 0 <= r["product"] <= 65535)
        or any(
            type(r[k]) is not bool and r[k] is not None
            for k in ("security", "mandatory", "reset")
            if k in r
        )
        or type(r["bootloader"]) not in (int, type(None))
        for r in rows
    ):
        return False
    with database() as db:
        db.execute("DELETE FROM products")
        db.executemany(
            "INSERT INTO products(company,product,hardware,name,version) VALUES(:company,:product,:hardware,:name,:version)",
            rows,
        )
        db.execute("UPDATE releases SET active=0")
        db.executemany(
            "INSERT INTO releases(data,active) VALUES(?,1) ON CONFLICT(data) DO UPDATE SET active=1",
            [(json.dumps(r),) for r in rows],
        )
    return True


# Only hardware-tested transitions can produce an update notification.
# company, product, hardware, bootloader, installed version, target version
CONFIRMED_UPGRADES: frozenset[tuple[int, int, str, int, str, str]] = frozenset()


def requirements_met(minimum, installed):
    if minimum is None or minimum == {}:
        return True
    if not isinstance(minimum, dict) or set(minimum) != {"0"}:
        return False
    required = version_key(minimum["0"])
    return required is not None and installed >= required


def compare(device, rows):
    result = {
        k: device.get(k)
        for k in (
            "name",
            "address",
            "uuid",
            "company",
            "product",
            "hardware",
            "firmware",
            "bootloader",
        )
    }
    candidates = [
        r
        for r in rows
        if (r["company"], r["product"]) == (result["company"], result["product"])
        and r["target"] == 0
        and r["dfu"]
    ]
    hw = result["hardware"]
    exact = [
        r
        for r in candidates
        if hw not in ("", None, 0, "0") and r["hardware"] == str(hw)
    ]
    latest = max(
        exact or candidates, key=lambda r: version_key(r["version"]), default=None
    )
    installed = version_key(result["firmware"])
    # The catalog BL field has no confirmed compatibility semantics yet.
    if not device.get("verified") or not result["uuid"]:
        state = "identity"
    elif not candidates:
        state = "unknown"
    elif not exact:
        state = "hardware"
    elif not installed:
        state = "version"
    elif installed >= version_key(latest["version"]):
        state = "current"
    elif not requirements_met(latest.get("minimum"), installed):
        state = "minimum"
    elif latest["bootloader"] is None or str(result["bootloader"]) != str(
        latest["bootloader"]
    ):
        state = "bootloader"
    elif (
        latest["company"],
        latest["product"],
        latest["hardware"],
        latest["bootloader"],
        result["firmware"],
        latest["version"],
    ) in CONFIRMED_UPGRADES:
        state = "compatible"
    else:
        state = "dfu"
    return result | {"state": state, "latest": latest, "install": False}


def notification(net, device):
    if not isinstance(device["uuid"], str) or not device["uuid"]:
        return
    key = (
        "lichtpfad_" + hashlib.sha256((net + device["uuid"]).encode()).hexdigest()[:24]
    )
    target = device["latest"]["version"] if device["state"] == "compatible" else ""
    with database() as db:
        previous = db.execute(
            "SELECT version FROM notices WHERE id=?", (key,)
        ).fetchone()
    if (previous[0] if previous else "") == target:
        return
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        return
    body = {"notification_id": key}
    if target:
        body.update(
            title="Lichtpfad",
            message=f"{device['address']} · {device['firmware']} → {target}",
        )
    service = "create" if target else "dismiss"
    try:
        with httpx.Client(timeout=5, trust_env=False) as client:
            client.post(
                "http://supervisor/core/api/services/persistent_notification/"
                + service,
                headers={"Authorization": "Bearer " + token},
                json=body,
            ).raise_for_status()
    except httpx.HTTPError:
        return
    with database() as db:
        db.execute("INSERT OR REPLACE INTO notices VALUES(?,?)", (key, target))


check_lock = threading.Lock()


def check_firmware(indices, slot=None):
    if not check_lock.acquire(blocking=False):
        raise HTTPException(409)
    try:
        online = update_cache()
        with database() as db:
            rows = [
                json.loads(r[0])
                for r in db.execute("SELECT data FROM releases WHERE active=1")
            ]
        for index in indices:
            try:
                _, net = gateway(index)
            except HTTPException:
                logging.getLogger(__name__).warning(
                    "Skipping invalid gateway %d", index
                )
                continue
            try:
                devices = inventory(index)
                live = True
            except (HTTPException, KeyError, TypeError):
                live = False
                with database() as db:
                    devices = [
                        json.loads(r[0])
                        for r in db.execute(
                            "SELECT actual FROM devices WHERE net=?", (net,)
                        )
                    ]
            results = [compare(d, rows) for d in devices]
            with database() as db:
                db.execute(
                    "INSERT INTO checks(net,catalog_ok,gateway_ok,result) VALUES(?,?,?,?)",
                    (net, online, live, json.dumps(results)),
                )
                db.execute(
                    "DELETE FROM checks WHERE net=? AND id NOT IN (SELECT id FROM checks WHERE net=? ORDER BY id DESC LIMIT 90)",
                    (net, net),
                )
            if live and online:
                for d in results:
                    notification(net, d)
        if slot and online:
            with database() as db:
                db.execute("INSERT OR REPLACE INTO settings VALUES('slot',?)", (slot,))
    finally:
        check_lock.release()


@app.post("/api/{index}/journal")
def sync_journal(index: int):
    item, net = gateway(index)
    report = fetch(item, "/api/v2/config/changes")
    with database() as db:
        return journal.ingest(db, net, report)


def daily_slot(now):
    return (now.date() - timedelta(days=int(now.hour < 3))).isoformat()


def monitor(item, now):
    net = item["net"]
    key = "monitor/" + net
    with database() as db:
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    history = json.loads(row[0]) if row else []
    if history and 0 <= now - history[-1][0] < 300:
        return
    try:
        if not item.get("host") or not discovery.private(item["host"]):
            raise HTTPException(503)
        health = fetch(item, "/api/health")
        metrics = [
            health[k]
            for k in (
                "uptimeMs",
                "heapFreeMin",
                "httpStackFreeMin",
                "allocationFailures",
            )
        ]
        if not all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in metrics):
            raise ValueError
    except (HTTPException, ValueError, TypeError, KeyError):
        metrics = None
    history.append([now, metrics])
    with database() as db:
        db.execute(
            "INSERT OR REPLACE INTO settings VALUES(?,?)",
            (key, json.dumps(history[-288:])),
        )


@app.get("/api/{index}/resilience")
def resilience(index: int, request: Request):
    if request.state.role != "admin":
        raise HTTPException(403)
    net = selected(index)["net"]
    with database() as db:
        row = db.execute(
            "SELECT value FROM settings WHERE key=?", ("monitor/" + net,)
        ).fetchone()
    history = json.loads(row[0]) if row else []
    good = [v for _, v in history if v]
    copies = {}
    for name in administration.backups(DATA, net):
        try:
            copy = administration.snapshot(DATA, net, name)
            copies[name] = bytes.fromhex(copy["archive"]).startswith(b"LPCF") and bool(
                copy["editor"]["records"]
            )
        except (InvalidTag, HTTPException, OSError, ValueError, TypeError, KeyError):
            copies[name] = False
    return {
        "samples": len(history),
        "offline": len(history) - len(good),
        "restarts": sum(
            ((b[0] - a[0]) & 0xFFFFFFFF) > 0x7FFFFFFF
            for a, b in itertools.pairwise(good)
        ),
        "heap": min((r[1] for r in good), default=None),
        "stack": min((r[2] for r in good), default=None),
        "failures": max((r[3] for r in good), default=None),
        "copies": copies,
    }


def schedule(stop):
    attempted = None
    retry = 0
    while not stop.is_set():
        try:
            slot = daily_slot(datetime.now())
            with database() as db:
                last = db.execute(
                    "SELECT value FROM settings WHERE key='slot'"
                ).fetchone()
            configured = gateways()
            count = len(configured)
            for index, item in enumerate(configured):
                if not stop.is_set() and "net" in item:
                    monitor(item, int(time.time()))
                if item.get("automatic_backup") and item["host"] and not stop.is_set():
                    names = administration.backups(DATA, item["net"])
                    if not names or time.time_ns() - int(names[0]) >= 86400 * 10**9:
                        try:
                            backup(index)
                        except (
                            OSError,
                            ValueError,
                            HTTPException,
                            sqlite3.Error,
                            httpx.HTTPError,
                            KeyError,
                            TypeError,
                        ):
                            logging.getLogger(__name__).warning(
                                "Gateway %d backup unavailable", index
                            )
                if item.get("journal") is True and not stop.is_set():
                    try:
                        sync_journal(index)
                    except (OSError, ValueError, HTTPException, sqlite3.Error):
                        logging.getLogger(__name__).warning(
                            "Gateway %d journal unavailable", index
                        )
            if (
                count
                and last != (slot,)
                and (slot != attempted or time.monotonic() >= retry)
            ):
                check_firmware(range(count), slot)
                attempted = slot
                retry = time.monotonic() + 900
        except (OSError, ValueError, HTTPException, sqlite3.Error):
            logging.getLogger(__name__).warning("Firmware check unavailable")
        stop.wait(60)


vendor_demo = vendor_simulation.Simulator()


class VendorPreview(BaseModel, extra="forbid", strict=True):
    field: int
    before: int | list[int]
    target: int | list[int]
    drop_reply: bool = False


class VendorSession(BaseModel, extra="forbid", strict=True):
    session: str = Field(pattern=r"^[a-zA-Z0-9_-]{32}$")


class VendorApproval(VendorSession):
    token: str = Field(pattern=r"^[a-zA-Z0-9_-]{32}$")


@app.get("/api/simulation/vendor/catalog")
def vendor_catalog():
    return {"simulation": True, "fields": vendor_codec.catalog()}


def run_vendor_demo(request, operation, command):
    try:
        return operation(
            request.headers.get("x-remote-user-id", ""), **command.model_dump()
        )
    except vendor_simulation.Conflict:
        raise HTTPException(409, "Simulation preview unavailable") from None
    except ValueError:
        raise HTTPException(422, "Unsupported simulation value") from None


@app.post("/api/simulation/vendor/preview")
def vendor_preview(request: Request, command: VendorPreview):
    return run_vendor_demo(request, vendor_demo.preview, command)


@app.post("/api/simulation/vendor/confirm")
def vendor_confirm(request: Request, command: VendorApproval):
    return run_vendor_demo(request, vendor_demo.step, command)


@app.post("/api/simulation/vendor/restore")
def vendor_restore(request: Request, command: VendorSession):
    return run_vendor_demo(request, vendor_demo.step, command)


simulation_lock = threading.Lock()


simulation_session = None


def simulation_action(owner, token, action, blob=None):
    global simulation_session
    now = time.monotonic()
    if simulation_session and simulation_session[2] <= now:
        simulation_session = None
    if blob is not None:
        if simulation_session and simulation_session[0] != owner:
            raise HTTPException(409)
        job = dfu.Rehearsal(blob)
    else:
        if not simulation_session or simulation_session[:2] != (owner, token):
            raise HTTPException(409)
        job = simulation_session[3]
    simulation_session = None
    result = job.advance(action)
    if not job.closed:
        key = secrets.token_urlsafe(24)
        simulation_session = (owner, key, now + 120, job)
        result["token"] = key
    return result


class SimulationCommand(BaseModel, extra="forbid"):
    token: str = Field(min_length=32, max_length=32)
    action: Literal["next", "interrupt", "cancel"]


@app.post("/api/{index}/firmware/step")
def simulation_step(index: int, command: SimulationCommand, request: Request):
    owner = (gateway(index)[1], request.headers.get("x-remote-user-id", ""))
    if not simulation_lock.acquire(blocking=False):
        raise HTTPException(409)
    try:
        return simulation_action(owner, command.token, command.action)
    except dfu.ProtocolError:
        raise HTTPException(409, "Checkpoint failed") from None
    finally:
        simulation_lock.release()


@app.post("/api/{index}/firmware/rehearse")
async def simulate_upload(index: int, request: Request):
    gateway(index)
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415)
    if not simulation_lock.acquire(blocking=False):
        raise HTTPException(409)
    try:
        blob = bytearray()
        async with asyncio.timeout(30):
            async for chunk in request.stream():
                if len(blob) + len(chunk) > dfu.SIZE:
                    raise HTTPException(413)
                blob.extend(chunk)
        if request.headers.get("x-dfu-simulation") == "step":
            owner = (gateway(index)[1], request.headers.get("x-remote-user-id", ""))
            return simulation_action(owner, None, "next", blob)
        if request.headers.get("x-dfu-simulation") == "recovery":
            return await asyncio.to_thread(dfu.rehearse_recovery, blob)
        return dfu.rehearse(blob)
    except TimeoutError:
        raise HTTPException(408) from None
    except ValueError:
        raise HTTPException(422, "Unsupported or incomplete SFU") from None
    finally:
        simulation_lock.release()


@app.post("/api/{index}/firmware/adapter")
async def choose_adapter(index: int, address: str):
    gateway(index)
    if address and address not in [a["address"] for a in await local_adapters()]:
        raise HTTPException(409)
    with database() as db:
        db.execute("INSERT OR REPLACE INTO settings VALUES('adapter',?)", (address,))
    return {"address": address}


@app.get("/api/{index}/firmware")
async def firmware(index: int):
    _, net = gateway(index)
    available = await local_adapters()
    with database() as db:
        choice = db.execute("SELECT value FROM settings WHERE key='adapter'").fetchone()
        history = db.execute(
            "SELECT created,catalog_ok,gateway_ok,result FROM checks WHERE net=? ORDER BY id DESC LIMIT 20",
            (net,),
        ).fetchall()
        updated = db.execute("SELECT MAX(updated) FROM products").fetchone()[0]
    preferred = [a["address"] for a in available if a["name"] == "BT Rpi HWR"]
    selected = (
        choice[0]
        if choice and choice[0]
        else preferred[0]
        if len(preferred) == 1
        else ""
    )
    return {
        "adapters": available,
        "selected": selected,
        "updated": updated,
        "history": [
            {
                "time": h[0],
                "catalog": h[1],
                "gateway": h[2],
                "devices": json.loads(h[3]),
            }
            for h in history
        ],
    }


@app.post("/api/{index}/firmware")
def manual_check(index: int):
    gateway(index)
    check_firmware([index])
    return {"checked": True}


@app.post("/api/{index}/catalog")
def refresh_catalog(index: int):
    gateway(index)
    with check_lock:
        if not update_cache():
            raise HTTPException(502, "Catalog unavailable")
    return products(index)


@app.get("/api/{index}/catalog")
def products(index: int):
    devices = inventory(index)
    result = []
    with database() as db:
        for device in devices:
            matches = []
            if device["verified"] and device["hardware"]:
                matches = db.execute(
                    """SELECT DISTINCT name,version,updated FROM products
                    WHERE company=? AND product=? AND hardware=?""",
                    (device["company"], device["product"], device["hardware"]),
                ).fetchall()
            result.append(
                {
                    k: device[k]
                    for k in ("name", "model", "product", "firmware", "hardware")
                }
                | {"catalog": matches}
            )
    return result


def selected(index):
    items = gateways()
    if not 0 <= index < len(items):
        raise HTTPException(404)
    return items[index]


@app.get("/api/{index}/admin")
def admin(index: int, request: Request):
    item = selected(index)
    settings = {
        k: item.get(k, "" if k == "certificate" else False)
        for k in administration.Settings.model_fields
        if k != "archive_pairing"
    }
    result = {
        "settings": settings,
        "role": request.state.role,
        "lab": LAB,
        "identified": bool(request.headers.get("x-remote-user-id")),
        "paired": bool(item.get("archive_pairing")),
        "access": bool(item.get("service")),
        "delegated": item.get("username") == "lp-manager",
        "online": False,
        "snapshots": administration.backups(DATA, item["net"])
        if request.state.role == "admin"
        else [],
        "restricted": bool(
            json.loads((DATA / "options.json").read_text()).get("roles")
        ),
        "transport": "https" if item.get("https") else "http",
    }
    if discovery.private(item["host"]):
        try:
            fetch(item, "/api/health")
            result["online"] = True
            info = fetch(item, "/api/v2/release")
            result["release"] = {k: info[k] for k in ("version", "locked")}
        except (HTTPException, KeyError):
            pass
    return result


@app.post("/api/{index}/admin")
def configure(index: int, values: administration.Settings):
    item = selected(index)
    identity = {}
    if values.certificate and not values.https:
        raise HTTPException(422)
    if values.https or values.archive_pairing:
        candidate = gateway(index)[0] | {
            "https": values.https,
            "certificate": values.certificate,
        }
        identity = fetch(candidate, "/api/v2/config/status")
        administration.require(
            identity.get("device") and identity.get("network"), "Invalid endpoint"
        )
        if values.certificate:
            with database() as db:
                if db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ha_gateways'"
                ).fetchone():
                    bound = db.execute(
                        "SELECT mac FROM ha_gateways WHERE net=?", (item["net"],)
                    ).fetchone()
                    if bound:
                        administration.require(
                            identity["device"].lower() == bound[0].lower(),
                            "Different gateway",
                        )
        if values.https and not item.get("https") and not values.certificate:
            prior = fetch(item, "/api/v2/config/status")
            administration.require(
                all(prior[k] == identity[k] for k in ("device", "network")),
                "Different gateway",
            )
    with database() as db:
        administration.configure(db, DATA, item["net"], values, identity)
    return {}


@app.post("/api/{index}/access/{action}")
def access(index: int, action: Literal["rotate", "revoke"]):
    item = selected(index)
    administration.require(item.get("service") and os.getenv("SUPERVISOR_TOKEN"))
    try:
        discovery.access(
            os.environ["SUPERVISOR_TOKEN"], item["service"], action == "rotate"
        )
    except (OSError, ValueError, KeyError, WebSocketException):
        raise HTTPException(502, "Access change failed") from None
    return {"state": "submitted"}


@app.post("/api/{index}/backup")
def backup(index: int):
    item, net = gateway(index)
    return {"name": administration.backup(DATA, net, item, fetch, configuration(index))}


@app.get("/api/{index}/snapshot/{name}/{part}")
def download(
    index: int, name: str, part: Literal["archive", "editor", "configuration"]
):
    record = administration.snapshot(DATA, selected(index)["net"], name)
    if part == "archive":
        return Response(
            bytes.fromhex(record[part]), media_type="application/octet-stream"
        )
    return record[part]


@app.post("/api/{index}/snapshot/{name}/restore")
def restore(index: int, name: str):
    item, net = gateway(index)
    record = administration.snapshot(DATA, net, name)
    identity = fetch(item, "/api/v2/config/status")
    administration.require(all(identity[k] == record[k] for k in ("device", "network")))
    return save(index, Configuration.model_validate(record["configuration"]))


@app.post("/api/{index}/scan")
def scan(index: int):
    return fetch(gateway(index)[0], "/api/groups", {"action": "scan"})


class ScanRetry(BaseModel, extra="forbid"):
    revision: int = Field(strict=True, ge=1, le=0xFFFFFFFF)


@app.post("/api/{index}/scan/retry")
def retry_scan(index: int, command: ScanRetry):
    item, _ = gateway(index)
    with administration.LOCK:
        state = fetch(item, "/api/groups")
        administration.require(
            isinstance(state, dict)
            and type(state.get("revision")) is int
            and state["revision"] == command.revision
            and type(state.get("busy")) in (bool, int)
            and state["busy"] == 0
            and type(state.get("retry")) in (bool, int)
            and state["retry"] == 1,
            "No matching fresh idle scan",
        )
        # Firmware rechecks freshness and revision under its own mutex.
        try:
            with gateway_config.client_connection(item, 8) as client:
                response = client.post(
                    "/api/groups",
                    params={"action": "retry", "revision": command.revision},
                )
                if response.status_code == 409:
                    raise HTTPException(409, "Scan changed or unavailable")
                if response.status_code != 200 or response.json() != {}:
                    raise HTTPException(502, "Unexpected scan acknowledgement")
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, "Scan retry unconfirmed") from None
    return {"submitted": True, "revision": command.revision}


@app.post("/api/{index}/edit")
def edit(index: int, change: administration.Edit, request: Request):
    if change.resource == "remove" and not LAB:
        raise HTTPException(409, "Isolated lab required")
    item, net = gateway(index)
    with administration.LOCK:
        return administration.preview(
            item, net, change, fetch, request.headers.get("x-remote-user-id", "")
        )


@app.post("/api/{index}/edit/{token}")
def submit(index: int, token: str, request: Request):
    item, net = gateway(index)
    with administration.LOCK:
        result = administration.confirm(
            item, net, token, fetch, request.headers.get("x-remote-user-id", "")
        )
    with database() as db:
        db.execute(
            "INSERT INTO transactions(net,action,result) VALUES(?,?,?)",
            (net, "edit/" + result["resource"], json.dumps([result])),
        )
    return result


def migration_report(directory, raw, sender):
    data = steinel.parse(raw)
    projection = mesh_setup.encode(data, sender)
    reservation = gateway_config.sender_path(directory, data["meshUUID"], sender)
    if reservation.exists():
        raise HTTPException(409, "Sender already reserved")
    return {
        "sender": sender,
        "nodes": len(data["nodes"]),
        "elements": sum(len(n["elements"]) for n in data["nodes"]),
        "bytes": len(projection),
    }


def recover(index, action, password, payload):
    try:
        if action == "export":
            record = administration.snapshot(
                DATA, selected(index)["net"], payload.decode("ascii")
            )
            return portable.download("lichtpfad.lpr", recovery.seal(record, password))
        sender = None
        if action in ("stage", "rehearse"):
            sender = int.from_bytes(payload[:2], "little")
            payload = payload[2:]
        record, raw = recovery.unpack(payload, password)
        config = Configuration.model_validate(record["configuration"])
        if action in ("stage", "rehearse"):
            report = migration_report(DATA, raw, sender)
            if action == "rehearse":
                return report
        if action == "editor":
            return portable.download(
                "editor.json",
                json.dumps(record["editor"], separators=(",", ":")).encode(),
            )
        if action == "archive":
            return portable.download("network.lpcfg", bytes.fromhex(record["archive"]))
        if action == "inspect":
            return {
                "revision": str(record["revision"]),
                "profiles": len(config.profiles),
                "edges": len(config.neighbors),
                "records": len(record["editor"]["records"]),
                "nodes": len(steinel.parse(raw)["nodes"]),
            }
        item, net = gateway(index)
        with gateway_config.LOCK, gateway_config.client_connection(item) as client:
            info = gateway_config.request(client, "status")
            administration.require(
                info["network"] == record["network"] and info["phase"] == 0
            )
            if action == "restore":
                current = lpcfg.decode(gateway_config.export(client), password)[0]
                administration.require(current == raw, "Archive mismatch")
                save(index, config)
                return {"verified": configuration(index) == config.model_dump()}
            administration.require(
                action == "stage"
                and sender
                and info["device"] != record["device"]
                and info.get("archiveOnly")
                and not info["bytes"]
            )
            result = gateway_config.stage(
                client,
                DATA,
                net,
                bytes.fromhex(record["archive"]),
                password,
                sender=sender,
                pairing=item.get("archive_pairing"),
            )
            return {
                k: result[k] for k in ("token", "revision", "sender", "setupRestart")
            }
    except (ValueError, TypeError, KeyError, OSError, IndexError, httpx.HTTPError):
        raise HTTPException(422, "Recovery verification failed") from None


@app.post("/api/{index}/recovery/{action}")
async def recovery_action(
    index: int,
    action: Literal[
        "export", "inspect", "editor", "archive", "restore", "stage", "rehearse"
    ],
    request: Request,
):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > recovery.LIMIT + 516:
            raise HTTPException(413)
        body.extend(chunk)
    length = int.from_bytes(body[:2], "little")
    if not 12 <= length <= 512 or len(body) <= 2 + length:
        raise HTTPException(422)
    return await asyncio.to_thread(
        recover, index, action, bytes(body[2 : 2 + length]), bytes(body[2 + length :])
    )


@app.get("/api/{index}/{view}")
def diagnostics(index: int, view: str):
    item, net = gateway(index)
    routes = {
        "commission": "/api/v2/commission",
        "health": "/api/health",
        "groups": "/api/v2/topology",
        "schedules": "/api/schedules",
        "jobs": "/api/v2/jobs",
        "properties": "/api/v2/properties",
        "capabilities": "/api/v2/capabilities",
    }
    if view not in routes:
        raise HTTPException(404)
    result = fetch(item, routes[view])
    if view == "commission":
        result["lab"] = LAB
    if view == "groups":
        with database() as db:
            db.execute("DELETE FROM groups WHERE net=?", (net,))
            db.executemany(
                "INSERT INTO groups VALUES(?,?,?)",
                [(net, g[1], g[0]) for g in result["groups"] if g[1]],
            )
    return result


app.mount(
    "/",
    StaticFiles(directory=Path(__file__).parent / "dist", html=True, check_dir=False),
)
