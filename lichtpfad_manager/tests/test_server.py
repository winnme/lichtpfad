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
        assert db.execute("pragma user_version").fetchone() == (2,)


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
