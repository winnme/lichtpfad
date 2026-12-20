import os
from pathlib import Path

import pytest

import steinel


@pytest.fixture
def network():
    return {
        "meshName": "Example",
        "meshUUID": "01" * 16,
        "netKeys": [{"index": 0, "key": "02" * 16}],
        "appKeys": [{"index": 1, "boundNetKey": 0, "key": "03" * 16}],
        "nodes": [
            {
                "name": "A",
                "unicastAddress": "0002",
                "deviceKey": "04" * 16,
                "elements": [
                    {
                        "index": 0,
                        "models": [
                            {
                                "modelId": "1100",
                                "publish": {"address": "C001"},
                                "subscribe": [],
                            }
                        ],
                    }
                ],
            }
        ],
        "steinel": {
            "groupInfos": [
                {"groupAddress": 49152, "presentAmbientLightLevelSensorId": "one"}
            ],
            "nodeInfos": [{"nodeAddress": 2, "groupAddress": 49152}],
            "presentAmbientLightLevelSensors": [
                {"id": "one", "nodeAddress": 2, "elementAddress": 2, "enabled": True}
            ],
            "unknown": {"nested": [True, None]},
        },
    }


def test_project_conflicting_reference_rejected(network):
    assert steinel.project(network)["functions"][0]["lux"] == [49153]
    network["steinel"]["nodeInfos"][0]["presentAmbientLightLevelSensorId"] = "two"
    with pytest.raises(ValueError):
        steinel.project(network)


@pytest.mark.skipif(not os.getenv("LICHTPFAD_REFERENCE"), reason="private reference")
def test_project_reference_resolves_roles():
    data = steinel.parse(Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes())
    p = steinel.project(data)
    assert len(data["steinel"]) == 38
    assert [
        len(p[k])
        for k in ("areas", "zones", "products", "groups", "profiles", "scenes")
    ] == [1, 1, 2, 3, 3, 4]
    (f,) = p["functions"]
    assert f["leader"] == 5 and f["switch"] == f["motion"] == [49152]
    assert f["control"] == f["lux"] == [49153]
    assert sorted(s["element"] for s in p["sensors"] if s["enabled"]) == [4, 5, 8]
    (profile,) = [r for r in p["profiles"] if f["group"] in r["addresses"]]
    assert [
        profile[k]
        for k in ("mode", "main", "seconds", "base", "baseSeconds", "lux", "constant")
    ] == ["FULL", 100, 120, 10, 300, 20, False]


def test_portable_authenticated_roundtrip(network):
    import json

    import lpcfg

    raw = json.dumps(network, indent=2).encode()
    secret = os.urandom(24)
    extensions = [(32769, b"unknown")]
    blob = lpcfg.encode(raw, secret, 42, extensions)
    assert blob.startswith(b"LPCF") and b"Example" not in blob
    assert lpcfg.decode(blob, secret) == (raw, 42, extensions)
    for broken in (
        blob[:40],
        blob[:-1],
        blob[:12] + bytes([blob[12] ^ 1]) + blob[13:],
        blob[:-1] + bytes([blob[-1] ^ 1]),
    ):
        with pytest.raises(ValueError):
            lpcfg.decode(broken, secret)
    with pytest.raises(ValueError):
        lpcfg.decode(blob, os.urandom(24))


@pytest.mark.skipif(not os.getenv("LICHTPFAD_REFERENCE"), reason="private reference")
def test_portable_reference_exact():
    import lpcfg

    raw = Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
    secret = os.urandom(32)
    blob = lpcfg.encode(raw, secret)
    assert len(blob) < 16384
    assert lpcfg.decode(blob, secret) == (raw, 1, [])


def test_cloud_credentials_encrypted_and_revocable(network, tmp_path, monkeypatch):
    import json

    import portable

    net = network["meshUUID"]
    path = tmp_path / "cloud.enc"
    secret = os.urandom(24)
    credentials = {"email": "user@example.invalid", "password": os.urandom(16).hex()}

    def fetch(account, endpoint):
        assert account["password"] == credentials["password"]
        if endpoint == portable.QUERY:
            return json.dumps(
                {"networks": {"changed": [{"name": "Mesh", "nodes": 1, "id": net}]}}
            ).encode()
        assert endpoint == f"/project/network/{net}/backup"
        return json.dumps(network).encode()

    monkeypatch.setattr(portable, "fetch_cloud", fetch)
    entries = portable.cloud("login", secret, json.dumps(credentials).encode(), path)
    assert credentials["password"].encode() not in path.read_bytes()
    assert path.stat().st_mode & 0o077 == 0
    assert entries == portable.cloud("networks", secret, b"", path)
    assert (
        json.loads(portable.cloud("network", secret, net.encode(), path).body)
        == network
    )
    portable.cloud("logout", b"", b"", path)
    assert not path.exists()


@pytest.mark.anyio
async def test_ingress_portable_export_and_restore(network):
    import json
    import struct

    import httpx

    import server

    raw = json.dumps(network).encode()
    password = os.urandom(32)
    prefix = struct.pack("<H", len(password)) + password
    transport = httpx.ASGITransport(app=server.app, client=("172.30.32.2", 1000))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:

        async def request(action, body):
            return await api.post(
                "/api/portable/" + action,
                content=prefix + body,
                headers={"X-Steinel": "1"},
            )

        assert (
            await api.post("/api/portable/protect", content=prefix + raw)
        ).status_code == 403
        assert (await request("preview", b"{")).status_code == 422
        assert (await request("diagnostics", raw)).json()["products"] == 1
        assert b"deviceKey" not in (await request("preview", raw)).content
        blob = (await request("protect", raw)).content
        assert blob.startswith(b"LPCF")
        assert (await request("original", blob)).content == raw
