"""Ingress-only gateway inventory. Credentials are read from Supervisor options."""

import ipaddress
import json
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

DATA = Path("/data")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def ingress(request: Request, call_next):
    if not request.client or request.client.host != "172.30.32.2":
        return Response(status_code=403)
    if request.method != "GET" and request.headers.get("x-steinel") != "1":
        return Response(status_code=403)
    response = await call_next(request)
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
            if db.execute("pragma user_version").fetchone()[0] != 2:
                raise HTTPException(503)
            yield db
    finally:
        db.close()


def gateways():
    return json.loads((DATA / "options.json").read_text())["gateways"]


def gateway(index):
    options = gateways()
    if not 0 <= index < len(options):
        raise HTTPException(404)
    item = options[index]
    try:
        host = ipaddress.IPv4Address(item["host"])
    except ValueError:
        raise HTTPException(422) from None
    if not any(
        host in ipaddress.ip_network(cidr)
        for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise HTTPException(422)
    return item, json.dumps([item["project"], item["network"], str(host)])


def fetch(item, path, values=None):
    auth = httpx.DigestAuth(item["username"], item["password"])
    try:
        with httpx.Client(
            base_url="http://" + item["host"], auth=auth, timeout=8, trust_env=False
        ) as client:
            response = (
                client.get(path) if values is None else client.post(path, params=values)
            )
            response.raise_for_status()
            return response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Gateway request failed") from None


@app.get("/api/projects")
def projects():
    return [{"project": g["project"], "network": g["network"]} for g in gateways()]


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


def lc_job(item, element, field, write=None):
    command = {"model": "1310", "address": element, "property": field}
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
            or status["model"] != "1310"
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
        maximum = lc_maximum(field)
        value = int.from_bytes(raw, "little")
        if value > maximum or len(raw) != (maximum.bit_length() + 7) // 8:
            raise HTTPException(409)
        return value, status["id"]
    raise HTTPException(504)


def lc_device(device, field, item):
    targets = [
        m["element"]
        for m in device["models"]
        if m["company"] is None
        and m["model"] == 0x1310
        and m["imported_app_key"] is not None
    ]
    if len(targets) != 1:
        raise HTTPException(409)
    device["element"] = targets[0]
    device[field], device["proof"] = lc_job(item, targets[0], field)
    return device


def observed(item, address, field):
    device = next(
        (d for d in fetch(item, "/api/v2/devices")["nodes"] if d["address"] == address),
        None,
    )
    mask = 8 if field == "threshold" else 16
    if (
        not device
        or not all(device.get(k) for k in ("verified", "available", "selected", "uuid"))
        or (isinstance(field, str) and not device["functions"] & mask)
        or device["pending_controls"]
    ):
        raise HTTPException(409)
    if isinstance(field, int):
        return lc_device(device, field, item)
    seen = device.get(field + "_seen_ms")
    if (
        not seen
        or not 0 <= device["uptime_ms"] - seen < min(180000, device["stale_after_ms"])
        or not 0 <= device[field] <= 0xFFFFFE
    ):
        raise HTTPException(409)
    return device


@app.post("/api/{index}/preview")
def preview(index: int, change: Change):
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
            (net, "preview/" + token, json.dumps(rows)),
        )
    return {"token": token, "rows": rows}


write_lock = threading.Lock()


def execute(item, row):
    field, address = row["field"], row["address"]
    if isinstance(field, int):
        time.sleep(5)
    current = observed(item, address, field).copy()
    if current["uuid"] != row["uuid"] or current[field] != row["before"]:
        return "changed"
    if current[field] == row["desired"]:
        return "unchanged"
    if isinstance(field, int):
        if current["element"] != row["element"]:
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
def confirm(index: int, token: str):
    item, net = gateway(index)
    if not write_lock.acquire(blocking=False):
        raise HTTPException(409)
    try:
        with database() as db:
            record = db.execute(
                """UPDATE transactions SET action='applying'
                WHERE net=? AND action=? AND created>datetime('now','-60 seconds')
                RETURNING id,result""",
                (net, "preview/" + token),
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


@app.get("/api/{index}/history")
def history(index: int):
    _, net = gateway(index)
    with database() as db:
        return [
            {"time": stamp, "action": action, "rows": json.loads(result)}
            for stamp, action, result in db.execute(
                "SELECT created,action,result FROM transactions WHERE net=? AND action IN ('applying','finished') ORDER BY id DESC LIMIT 20",
                (net,),
            )
        ]


def catalog_rows(payload):
    if payload.get("full") is not True:
        raise ValueError("Incomplete catalog")
    products = {p["id"]: p for p in payload["products"]["changed"] if p.get("btMesh")}
    versions = {
        f["id"]: [int(f[k]) for k in ("majorVersion", "minorVersion", "patchVersion")]
        for f in payload["firmwares"]["changed"]
    }
    rows = []
    for link in payload["productFirmwares"]["changed"]:
        product = products.get(link["productId"])
        version = versions.get(link["firmwareId"])
        if product and version:
            rows.append(
                (
                    int(product["companyIdentifier"]),
                    int(product["productIdentifier"]),
                    str(product["hwVersion"]),
                    str(product["name"]),
                    ".".join(map(str, version)),
                )
            )
    if not rows:
        raise ValueError("Empty catalog")
    return rows


@app.post("/api/{index}/catalog")
def refresh_catalog(index: int):
    gateway(index)
    try:
        # Fixed origin only. Never send gateway options or device data.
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
            rows = catalog_rows(response.json())
    except (httpx.HTTPError, TypeError, KeyError, ValueError, AttributeError):
        raise HTTPException(502, "Catalog unavailable") from None
    with database() as db:
        db.execute("DELETE FROM products")
        db.executemany(
            "INSERT INTO products(company,product,hardware,name,version) VALUES(?,?,?,?,?)",
            rows,
        )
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
