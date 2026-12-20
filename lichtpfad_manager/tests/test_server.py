import json

import httpx
import pytest

import server


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    entries = [
        {
            "project": "Home",
            "network": n,
            "host": "192.168.10.2",
            "username": "test",
            "password": "example",
        }
        for n in ("A", "B")
    ]
    (tmp_path / "options.json").write_text(json.dumps({"gateways": entries}))
    return entries


def client(host="172.30.32.2"):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=server.app, client=(host, 1234)),
        base_url="http://test",
    )


@pytest.mark.anyio
async def test_ingress_external_rejected(setup):
    async with client("127.0.0.1") as c:
        assert (
            await c.get("/api/projects", headers={"X-Forwarded-For": "172.30.32.2"})
        ).status_code == 403
    async with client() as c:
        assert (await c.get("/")).status_code == 200
        assert "password" not in (await c.get("/api/projects")).text
        assert (await c.post("/api/0/configuration", json={})).status_code == 403
        assert (await c.get("/api/0/import")).status_code == 404


@pytest.mark.anyio
async def test_restore_invalid_rolls_back(setup):
    path = "/api/0/configuration"
    values = {
        "profiles": [{"name": "A", "run_time": 20, "threshold": 30}],
        "neighbors": [{"origin": 49152, "target": 49153}],
    }
    async with client() as c:
        c.headers["x-steinel"] = "1"
        assert (await c.post(path, json=values)).json() == values
        assert (
            await c.post(path, json={**values, "profiles": values["profiles"] * 2})
        ).status_code == 409
        assert (
            await c.post(path, json={**values, "app_key": "unexpected"})
        ).status_code == 422
        assert (await c.get(path)).json() == values
        assert (await c.get("/api/1/configuration")).json()["profiles"] == []
    with server.database() as db:
        assert db.execute("pragma user_version").fetchone() == (3,)


@pytest.mark.anyio
async def test_inventory_multiple_elements_preserved(setup, monkeypatch):
    nodes = [
        {
            "address": n,
            "elements": 2,
            "models": [],
            "sensors": [{"address": n + i, "property": 78} for i in range(2)],
        }
        for n in (10, 20)
    ]
    monkeypatch.setattr(server, "fetch", lambda *args: {"nodes": nodes})
    async with client() as c:
        assert (await c.get("/api/0/devices")).json() == nodes
    with server.database() as db:
        assert db.execute("select count(*) from sensors").fetchone() == (4,)


@pytest.mark.anyio
async def test_confirm_partial_results_and_replay(setup, monkeypatch):
    nodes = [
        {
            "address": n,
            "uuid": str(n),
            "verified": True,
            "selected": True,
            "available": True,
            "functions": 8,
            "threshold": 15,
            "threshold_seen_ms": 100,
            "uptime_ms": 200,
            "stale_after_ms": 60000,
            "pending_controls": 0,
        }
        for n in (1, 2)
    ]

    def radio(item, path, values=None):
        if values and values["address"] == 1:
            nodes[0].update(
                threshold=values["value"], threshold_seen_ms=301, uptime_ms=302
            )
        return {"nodes": nodes}

    monkeypatch.setattr(server, "fetch", radio)
    monkeypatch.setattr(server.time, "sleep", lambda n: None)
    async with client() as c:
        c.headers["x-steinel"] = "1"
        plan = (
            await c.post(
                "/api/0/preview",
                json={"addresses": [1, 2], "field": "threshold", "value": 33},
            )
        ).json()
        assert nodes[0]["threshold"] == 15
        path = "/api/0/confirm/" + plan["token"]
        assert (
            await c.post(path, headers={"X-Remote-User-Id": "other"})
        ).status_code == 409
        assert (await c.post(path.replace("/0/", "/1/"))).status_code == 409
        assert [r["state"] for r in (await c.post(path)).json()] == [
            "confirmed",
            "unconfirmed",
        ]
        assert (await c.post(path)).status_code == 409
        assert (await c.get("/api/0/history")).json()[0]["rows"][0]["before"] == 15


def test_catalog_no_download_links(setup):
    payload = {
        "full": True,
        "products": {
            "changed": [
                {
                    "id": "A",
                    "btMesh": True,
                    "companyIdentifier": 1379,
                    "productIdentifier": 1,
                    "hwVersion": 2,
                    "name": "Lamp",
                }
            ]
        },
        "firmwares": {
            "changed": [
                {
                    "id": "F",
                    "majorVersion": 1,
                    "minorVersion": 2,
                    "patchVersion": 3,
                    "download": "unused",
                }
            ]
        },
        "productFirmwares": {"changed": [{"productId": "A", "firmwareId": "F"}]},
    }
    assert server.catalog_rows(payload) == [(1379, 1, "2", "Lamp", "1.2.3")]
    with pytest.raises(ValueError):
        server.catalog_rows({**payload, "full": False})


@pytest.mark.anyio
async def test_commission_imported_no_writes(setup, monkeypatch):
    monkeypatch.setattr(server, "LAB", True)

    def radio(item, path, values=None):
        assert values is None
        return {"mode": "imported"}

    monkeypatch.setattr(server, "fetch", radio)
    async with client() as c:
        c.headers["x-steinel"] = "1"
        for action in ("create", "resume", "provision"):
            response = await c.post(
                "/api/0/commission",
                json={"action": action, "confirm": "CREATE_LOCAL_NETWORK"},
            )
            assert response.status_code == 409


def test_lc_profile_readback_requires_same_job(monkeypatch):
    state = {
        "id": 123,
        "model": "1310",
        "property": 46,
        "address": 101,
        "state": "value",
        "raw": "0102",
    }

    def fetch(item, path, values=None):
        if path == "/api/v2/jobs":
            return state
        if path == "/api/v2/lc/apply":
            assert values["confirm"] == 123 and values["before"] == 513
            state["raw"] = "0500"
        return {"id": 123}

    monkeypatch.setattr(server, "fetch", fetch)
    monkeypatch.setattr(server.time, "sleep", lambda s: None)
    assert server.lc_job({}, 101, 46) == (513, 123)
    assert server.lc_job({}, 101, 46, {"confirm": 123, "value": 5, "before": 513}) == (
        5,
        123,
    )
    state["id"] = 124
    with pytest.raises(server.HTTPException):
        server.lc_job({}, 101, 46)
    with pytest.raises(server.HTTPException):
        server.lc_maximum(50)


def spot():
    return {
        "uuid": "a" * 32,
        "name": "Left",
        "company": 1379,
        "product": 6999,
        "address": 1,
        "elements": 1,
        "sensors": [],
        "verified": True,
        "hardware": "",
        "firmware": "1.9.0",
    }


def image(version="1.9.0"):
    return {
        "company": 1379,
        "product": 6999,
        "hardware": "1",
        "version": version,
        "target": 0,
        "dfu": True,
        "bootloader": 7,
        "name": "Spot ONE SC",
    }


def test_compare_identity_hardware_bootloader_and_versions():
    d = spot()
    rows = [image(), image("1.7.0")]
    assert server.compare(d, rows)["state"] == "hardware"
    d["hardware"] = "0"
    assert server.compare(d, rows)["state"] == "hardware"
    d["hardware"] = "1"
    assert server.compare(d, rows)["state"] == "current"
    assert server.compare(d, [image("1.8.0")])["state"] == "current"
    assert server.compare(d | {"verified": False}, rows)["state"] == "identity"
    assert server.compare(d | {"company": 1}, rows)["state"] == "unknown"
    assert server.compare(d | {"firmware": "bad"}, rows)["state"] == "version"
    rows.extend([image("1.10.0"), image("2.0.0") | {"target": 4}])
    result = server.compare(d, rows)
    assert result["latest"]["version"] == "1.10.0"
    assert result["state"] == "bootloader"
    assert not server.compare(d | {"bootloader": 7}, rows)["install"]


@pytest.mark.anyio
async def test_manual_check_offline_cache_adapter_and_isolation(setup, monkeypatch):
    async def adapters():
        return [{"address": "AA", "name": "BT Rpi HWR", "powered": True}]

    def offline(*args):
        raise server.HTTPException(502)

    def failed():
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(server, "local_adapters", adapters)
    monkeypatch.setattr(server, "download_catalog", lambda: [image()])
    monkeypatch.setattr(server, "fetch", lambda *args: {"nodes": [spot()]})
    path = "/api/0/firmware"
    async with client() as c:
        assert (await c.post(path)).status_code == 403
        c.headers["x-steinel"] = "1"
        assert (await c.post(path)).status_code == 200
        cached = (await c.get(path)).json()
        assert cached["selected"] == "AA"
        assert (await c.post(path + "/adapter?address=remote")).status_code == 409
        assert (await c.post(path + "/adapter?address=AA")).status_code == 200
        assert not (await c.get("/api/1/firmware")).json()["history"]
        monkeypatch.setattr(server, "download_catalog", failed)
        monkeypatch.setattr(server, "fetch", offline)
        assert (await c.post(path)).status_code == 200
        data = (await c.get(path)).json()
        assert data["updated"] == cached["updated"]
        before, after = reversed(data["history"])
        assert before["gateway"] and before["catalog"]
        assert not after["gateway"] and not after["catalog"]
        assert before["devices"] == after["devices"]
        assert after["devices"][0]["state"] == "hardware"
        assert (await c.post(path + "/install")).status_code in (404, 405)


def test_daily_check_catchup_and_restart(setup, monkeypatch):
    assert server.daily_slot(server.datetime(2026, 1, 1, 2, 59)) == "2025-12-31"
    assert server.daily_slot(server.datetime(2026, 1, 1, 3)) == "2026-01-01"
    calls = []
    monkeypatch.setattr(
        server, "download_catalog", lambda: calls.append(1) or [image()]
    )
    monkeypatch.setattr(server, "fetch", lambda *args: {"nodes": [spot()]})
    for _ in range(2):
        stop = server.threading.Event()
        monkeypatch.setattr(stop, "wait", lambda _, event=stop: event.set())
        server.schedule(stop)
    assert calls == [1]


def test_persistent_notification_dedup_and_dismiss(setup, monkeypatch):
    calls = []

    def post(self, url, **kwargs):
        calls.append((url, kwargs["json"]))
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setenv("SUPERVISOR_TOKEN", "test")
    monkeypatch.setattr(httpx.Client, "post", post)
    d = server.compare(spot(), [image("1.10.0")])
    server.notification("A", d)
    assert not calls
    monkeypatch.setattr(
        server, "CONFIRMED_UPGRADES", {(1379, 6999, "1", 7, "1.9.0", "1.10.0")}
    )
    verified = spot() | {"hardware": "1", "bootloader": 7}
    for minimum in ({"0": "1.9.1"}, {"4": "1.0.0"}, {"0": "bad"}):
        assert (
            server.compare(verified, [image("1.10.0") | {"minimum": minimum}])["state"]
            == "minimum"
        )
    candidate = server.compare(verified, [image("1.10.0")])
    assert candidate["state"] == "compatible" and not candidate["install"]
    for _ in range(2):
        server.notification("A", candidate)
    server.notification("A", d)
    assert [url.split("/")[-1] for url, _ in calls] == ["create", "dismiss"]
    assert calls[0][1]["notification_id"] == calls[1][1]["notification_id"]


@pytest.mark.anyio
async def test_live_readonly_limits_ingress_and_disables_scheduler(setup, monkeypatch):
    monkeypatch.setattr(server, "LIVE_READONLY", True)
    with monkeypatch.context() as patch:
        patch.setattr(
            server.threading,
            "Thread",
            lambda *a, **kw: pytest.fail("Unexpected scheduler"),
        )
        async with server.lifespan(server.app):
            pass
    async with client() as c:
        assert (await c.get("/api/projects")).status_code == 403
    async with client("172.30.32.18") as c:
        result = await c.get("/api/projects")
        assert (
            result.status_code == 200 and result.headers["X-Lichtpfad-Read-Only"] == "1"
        )
        for path in (
            "0/configuration",
            "portable/login",
            "0/commission",
            "portable/gateway/0/stage",
        ):
            assert (
                await c.post("/api/" + path, headers={"X-Steinel": "1"}, json={})
            ).status_code == 403
    with pytest.raises(server.HTTPException) as exc:
        server.fetch(setup[0], "/api/v2/lc/apply", {})
    assert exc.value.status_code == 403


@pytest.mark.anyio
async def test_live_area_matches_only_the_configured_gateway(
    setup, tmp_path, monkeypatch
):
    setup.pop()
    (tmp_path / "options.json").write_text(json.dumps({"gateways": setup}))
    uid = "08" * 16
    status = {"network": "12" * 16, "revision": 1, "bytes": 912}
    plan = {**status, "identities": {"2": uid}, "zones": [{"group": 49152}]}
    (tmp_path / "reference.json").write_text(json.dumps(plan))
    async with client() as c:
        assert (await c.get("/api/0/areas")).status_code == 404
    monkeypatch.setattr(server, "LIVE_READONLY", True)

    def fetch(item, path):
        if path == "/api/v2/config/status":
            return status
        assert path == "/api/v2/devices"
        return {"nodes": [{"address": 2, "uuid": uid, "selected": True}]}

    monkeypatch.setattr(server, "fetch", fetch)
    async with client("172.30.32.18") as c:
        assert (await c.get("/api/projects")).json()[0]["reference"]
        assert (await c.get("/api/1/areas")).status_code == 404
        result = (await c.get("/api/0/areas")).json()
        assert result["reference"] == {"revision": 1, "zones": plan["zones"]}
        status["revision"] = 2
        assert (await c.get("/api/0/areas")).json()["reference"] == {"error": "archive"}


@pytest.mark.anyio
async def test_journal_reconnect_deduplicates_reports_gaps_and_fails_closed(
    setup, monkeypatch
):
    def events(n):
        return {
            "network": "11" * 16,
            "device": "ab" * 6,
            "sequence": n,
            "journalSupported": True,
            "changes": [
                {
                    "address": 2,
                    "sequence": i,
                    "uuid": "33" * 16,
                    "field": "threshold",
                    "before": 100 * i,
                    "actual": 100 * (i + 1),
                }
                for i in range(max(1, n - 15), n + 1)
            ],
        }

    report = events(2)

    def read(item, path):
        assert path == "/api/v2/config/changes"
        return report

    monkeypatch.setattr(server, "fetch", read)
    async with client() as c:
        path = "/api/0/journal"
        assert (await c.post(path)).status_code == 403
        c.headers["x-steinel"] = "1"
        first = (await c.post(path)).json()
        assert len(first["entries"]) == 2 and first["missing"] == 0
        assert (await c.post(path)).json() == first
        tx = first["entries"][0]["id"]
        _, net = server.gateway(0)
        with pytest.raises(server.HTTPException):
            server.transaction_rows(net, tx)
        rows = server.transaction_rows(net, tx, allow_journal=True)
        assert rows[0]["actual"] == 300
        server.journal.validate_origin(rows, report, {"meshUUID": report["network"]})
        with pytest.raises(server.HTTPException):
            server.journal.validate_origin(
                rows, dict(report, device="aa" * 6), {"meshUUID": report["network"]}
            )
        report["changes"][0]["actual"] = 500
        assert (await c.post(path)).status_code == 409
        report = events(1)
        assert (await c.post(path)).status_code == 409
        report = events(21)
        report["changes"][-1]["field"] = "motion"
        assert (await c.post(path)).status_code == 409
        report = events(21)
        result = (await c.post(path)).json()
        assert result["missing"] == 3 and len(result["entries"]) == 18
        assert (await c.post(path)).json() == result
        report["network"] = "44" * 16
        assert len((await c.post(path)).json()["entries"]) == 16
        report = {"journalSupported": False}
        assert not (await c.post(path)).json()["supported"]


def test_gateway_journal_production_readback_to_manager(setup, tmp_path):
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    firmware = root / "esphome/components/steinel_mesh"
    source = (firmware / "steinel_config.cpp").read_text()
    fixture = (root / "tests/lpcfg/changes.cpp").read_text()
    helpers = source[
        source.index("std::string hex_bytes(") : source.index("bool read_digest(")
    ]
    helpers += source[
        source.index("namespace {\nstd::mutex changes_mutex;") : source.index(
            "void SteinelMesh::config_api_("
        )
    ]
    start = source.index('if (path == "/api/v2/config/changes")')
    response = source[start : source.index('  result += "}";', start)]
    generated = tmp_path / "test.cpp"
    generated.write_text(
        fixture.replace("// PRODUCTION_HELPERS", helpers).replace(
            "// PRODUCTION_RESPONSE", response
        )
    )
    binary = tmp_path / "journal"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            root / "tests/lpcfg",
            "-I",
            firmware,
            generated,
            "-o",
            binary,
        ],
        check=True,
    )
    data = json.loads(subprocess.check_output([binary]))
    with server.database() as db:
        result = server.journal.ingest(db, "test", data)
    assert result["sequence"] == 2
    assert [(e["field"], e["before"], e["actual"]) for e in result["entries"]] == [
        ("run_time", 120000, 180000),
        ("threshold", 2000, 3000),
    ]


@pytest.mark.anyio
async def test_profile_review_requires_opt_in_and_binds_one_field(
    setup, monkeypatch, tmp_path
):
    import os
    import subprocess
    from pathlib import Path
    from uuid import UUID

    import lpcfg

    raw = (
        Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
        if os.getenv("LICHTPFAD_REFERENCE")
        else await server.asyncio.to_thread(
            subprocess.check_output, ["node", Path(__file__).with_name("example.mjs")]
        )
    )
    data = json.loads(raw)
    secret = os.urandom(24)
    blob = lpcfg.encode(raw, secret)
    info = {
        "phase": 0,
        "device": "001122334455",
        "network": UUID(data["meshUUID"]).hex,
        "revision": 1,
        "bytes": len(blob),
    }
    monkeypatch.setattr(server.gateway_config, "request", lambda c, action: info)
    monkeypatch.setattr(server.gateway_config, "export", lambda c: blob)
    monkeypatch.setattr(server.time, "sleep", lambda s: None)
    nodes = [
        {
            "address": int(n["unicastAddress"], 16),
            "uuid": n["UUID"],
            "functions": 24,
            "verified": True,
            "available": True,
            "selected": True,
            "pending_controls": 0,
            "threshold": 1900,
            "run_time": 100000,
            "threshold_seen_ms": 199,
            "run_time_seen_ms": 191,
            "uptime_ms": 200,
            "stale_after_ms": 60000,
        }
        for n in data["nodes"]
        if int(n["unicastAddress"], 16) in (2, 6)
    ]
    nodes.sort(key=lambda n: n["address"])
    nodes[1].update(threshold=2000, run_time_seen_ms=0)
    writes = []

    def radio(item, path, values=None):
        if values:
            assert path == "/steinel/node"
            writes.append(values)
            if values["command"] == "threshold":
                nodes[0].update(
                    threshold=values["value"], threshold_seen_ms=210, uptime_ms=211
                )
        else:
            assert path == "/api/v2/devices"
        return {"nodes": nodes}

    monkeypatch.setattr(server, "fetch", radio)
    async with client() as c:
        c.headers["x-steinel"] = "1"
        url = "/api/0/profile-review"
        confirm = "/api/0/profile-confirm"

        async def review():
            r = await c.post(url, content=secret)
            assert r.status_code == 200 and "uuid" not in r.text and "key" not in r.text
            return {(v["address"], v["field"]): v for v in r.json()["rows"]}

        async def approval(field="threshold"):
            return {"token": (await review())[2, field]["token"]}

        assert (await c.post(url, content=b"X" * 513)).status_code == 413
        assert (await c.post(url, content=os.urandom(24))).status_code == 422
        rows = await review()
        assert (
            rows[6, "run_time"]["state"] == "unavailable"
            and rows[6, "threshold"]["state"] == "equal"
        )
        assert not any("token" in v for v in rows.values())
        assert (await c.post(confirm, json={"token": "x" * 32})).status_code == 403
        for item in setup:
            item["profile_writes"] = True
        (tmp_path / "options.json").write_text(json.dumps({"gateways": setup}))
        nodes[0]["pending_controls"] = 1
        assert (await review())[2, "threshold"]["state"] == "unavailable"
        nodes[0]["pending_controls"] = 0
        uid = nodes[0]["uuid"]
        nodes[0]["uuid"] = nodes[1]["uuid"]
        assert (await c.post(url, content=secret)).status_code == 409
        nodes[0]["uuid"] = uid
        proof = await approval()
        info["device"] = "112233445566"
        assert (await c.post(confirm, json=proof)).status_code == 409
        proof = await approval()
        _, net = server.gateway(0)
        _, origin, actions = server.PROFILE_REVIEWS[net]
        server.PROFILE_REVIEWS[net] = (0, origin, actions)
        assert (await c.post(confirm, json=proof)).status_code == 409
        proof = await approval()
        nodes[0]["threshold"] = 1800
        assert (await c.post(confirm, json=proof)).json()["state"] == "changed"
        proof = await approval()
        assert (
            await c.post(confirm.replace("/0/", "/1/"), json=proof)
        ).status_code == 409
        assert (await c.post(confirm, json={**proof, "value": 1})).status_code == 422
        assert writes == []
        assert (
            await c.post(confirm, json=proof, headers={"X-Remote-User-Id": "other"})
        ).status_code == 409
        result = (await c.post(confirm, json=proof)).json()
        assert result["state"] == "confirmed" and result["actual"] == 2000
        assert (await c.post(confirm, json=proof)).status_code == 409
        assert writes == [{"address": 2, "command": "threshold", "value": 2000}]
        assert (await c.post(confirm, json=await approval("run_time"))).json()[
            "state"
        ] == "unconfirmed"
        assert len(writes) == 2 and writes[-1]["value"] == 120000
        history = (await c.get("/api/0/history")).json()
        assert (
            history[1]["rows"][0]["before"] == 1800 and history[1]["id"] == result["id"]
        )
        assert "token" not in json.dumps(history)


@pytest.mark.anyio
async def test_beta_refuses_physical_changes_before_radio_access(setup, monkeypatch):
    monkeypatch.setattr(server, "LAB", False)
    monkeypatch.setattr(
        server, "fetch", lambda *_: pytest.fail("Unexpected radio access")
    )
    async with client() as c:
        c.headers["x-steinel"] = "1"
        for action in ("create", "resume", "provision"):
            assert (
                await c.post(
                    "/api/0/commission", json={"action": action, "confirm": "test"}
                )
            ).status_code == 409
        assert (
            await c.post(
                "/api/0/edit", json={"resource": "remove", "fields": {"address": 2}}
            )
        ).status_code == 409


@pytest.mark.anyio
async def test_scan_retry_is_one_read_only_action_for_authorized_users(
    setup, monkeypatch
):
    (server.DATA / "options.json").write_text(
        json.dumps(
            {
                "gateways": setup,
                "roles": [
                    {"user_id": r, "role": r} for r in ("admin", "operator", "viewer")
                ],
            }
        )
    )
    state = {"revision": 0xFFFFFFFF, "busy": 0, "retry": 1}
    calls = []
    responses = [
        (200, {}),
        (200, {}),
        (409, {}),
        (200, {"token": 4}),
        (202, {}),
        (200, None),
    ]

    def route(request):
        assert request.url.path == "/api/groups"
        calls.append(request.method)
        if request.method == "GET":
            assert not request.url.query
            return httpx.Response(200, json=state)
        assert request.method == "POST"
        assert request.url.params.multi_items() == [
            ("action", "retry"),
            ("revision", "4294967295"),
        ]
        assert request.content == b""
        code, data = responses.pop(0)
        return httpx.Response(code, json=data)

    monkeypatch.setattr(
        server.gateway_config,
        "client_connection",
        lambda *_: httpx.Client(
            base_url="https://test", transport=httpx.MockTransport(route)
        ),
    )
    path = "/api/0/scan/retry"
    body = {"revision": state["revision"]}
    async with client() as c:
        c.headers["x-remote-user-id"] = "admin"
        assert (await c.post(path, json=body)).status_code == 403
        c.headers["x-steinel"] = "1"
        for user in ("viewer", "unknown"):
            c.headers["x-remote-user-id"] = user
            assert (await c.post(path, json=body)).status_code == 403
        c.headers["x-remote-user-id"] = "operator"
        assert (await c.post(path + "/apply", json=body)).status_code == 403
        for invalid in (
            {},
            body | {"action": "apply"},
            *({"revision": v} for v in [True, 0, -1, 2**32, "9", 1.0]),
        ):
            assert (await c.post(path, json=invalid)).status_code == 422
        assert calls == []
        for field, value in (
            ("revision", 42),
            ("busy", 1),
            ("retry", 0),
            ("busy", None),
            ("retry", "1"),
            ("revision", None),
        ):
            original = state[field]
            state[field] = value
            assert (await c.post(path, json=body)).status_code == 409
            state[field] = original
            assert calls == ["GET"]
            calls.clear()
        for user in ("operator", "admin"):
            c.headers["x-remote-user-id"] = user
            result = await c.post(path, json=body)
            assert result.json() == body | {"submitted": True}
            assert calls == ["GET", "POST"]
            calls.clear()
        for code in (409, 502, 502, 502):
            assert (await c.post(path, json=body)).status_code == code
            assert calls == ["GET", "POST"]
            calls.clear()
        assert not responses
