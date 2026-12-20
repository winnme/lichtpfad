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
    raw = Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
    proposed = steinel.preview_leader(raw, 9)
    assert proposed["functions"] == [dict(p["functions"][0], leader=9)]
    assert sorted(s["element"] for s in proposed["sensors"] if s["enabled"]) == [
        4,
        8,
        9,
    ]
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
async def test_ingress_portable_export_and_restore(network, tmp_path, monkeypatch):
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
        import gateway_config

        monkeypatch.setattr(server, "DATA", tmp_path)
        assert (await request("history", b"")).json() == []
        gateway_config.keep(tmp_path, blob)
        (entry,) = (await request("history", b"")).json()
        digest = entry["id"].encode()
        assert entry["bytes"] == len(blob)
        assert (await request("recall", digest)).content == blob
        assert (await request("recall", b"../cloud.enc")).status_code == 422
        prefix = prefix[:-1] + bytes([prefix[-1] ^ 1])
        assert (await request("recall", digest)).status_code == 422
        prefix = prefix[:-1] + password[-1:]
        next((tmp_path / "archives").glob("*.lpcfg")).write_bytes(
            (await request("protect", raw)).content
        )
        assert (await request("recall", digest)).status_code == 422


def test_updated_only_confirmed_independent_profile(network):
    import json
    from copy import deepcopy

    vendor = network["steinel"]
    network["nodes"][0]["UUID"] = "07" * 16
    vendor["nodeInfos"][0]["defaultSceneNumber"] = 3
    vendor["profiles"] = [{"name": "P", "id": "p", "sceneNumber": 3}]
    vendor["addressProfiles"] = [{"address": 2, "profileId": "p"}]
    vendor["lightingSettings"] = [{"profileId": "p", "mainLightTime": 120}]
    row = {
        "state": "confirmed",
        "uuid": "07" * 16,
        "field": "run_time",
        "address": 2,
        "before": 120000,
        "actual": 90000,
        "desired": 90000,
    }
    raw = json.dumps(network).encode()
    expected = deepcopy(network)
    expected["steinel"]["lightingSettings"][0]["mainLightTime"] = 90
    assert json.loads(steinel.updated(raw, [row])) == expected
    for change in (
        {"state": "unconfirmed"},
        {"uuid": "09" * 16},
        {"before": 1000},
        {"actual": 90001, "desired": 90001},
    ):
        with pytest.raises(ValueError):
            steinel.updated(raw, [row | change])


def test_store_interruption_and_recovery(network, tmp_path):
    import json
    import subprocess

    import lpcfg

    root = Path(__file__).resolve().parents[2]
    binary = tmp_path / "store"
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
            root / "esphome/components/steinel_mesh",
            root / "tests/lpcfg/roundtrip.cpp",
            "-o",
            binary,
        ],
        check=True,
    )
    secret = os.urandom(24)
    raw = (
        Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
        if os.getenv("LICHTPFAD_REFERENCE")
        else json.dumps(network).encode()
    )
    blob = lpcfg.encode(raw, secret)
    restored = subprocess.run([binary], input=blob, capture_output=True, check=True)
    assert restored.stdout == blob
    assert lpcfg.decode(restored.stdout, secret) == (raw, 1, [])


@pytest.mark.skipif(not os.getenv("LICHTPFAD_REFERENCE"), reason="private reference")
def test_updated_reference_one_product_only():
    raw = Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
    expected = steinel.parse(raw)
    node = next(
        n for n in expected["nodes"] if steinel.address(n["unicastAddress"]) == 2
    )
    vendor = expected["steinel"]
    (pid,) = [p["profileId"] for p in vendor["addressProfiles"] if p["address"] == 2]
    (settings,) = [s for s in vendor["brightnessSettings"] if s["profileId"] == pid]
    settings["minAmbientLuxLevel"] = 21
    row = {
        "state": "confirmed",
        "uuid": node["UUID"],
        "address": 2,
        "field": "threshold",
        "before": 2000,
        "actual": 2100,
        "desired": 2100,
    }
    assert steinel.parse(steinel.updated(raw, [row])) == expected


def test_programs_direction_and_schedule_records(network):
    import lpcfg

    vendor = network["steinel"]
    vendor["groupInfos"].append({"groupAddress": 49154})
    vendor["neighbors"] = [{"groupAddress": 49152, "neighborAddress": 49154}]
    vendor["profiles"] = [{"id": "p", "name": "Day", "sceneNumber": 1}]
    vendor["brightnessSettings"] = [
        {
            "profileId": "p",
            "operationTime": True,
            "startOperationTime": "17:00:00",
            "endOperationTime": "08:00:00",
        }
    ]
    vendor["neighborSettings"] = [
        {"profileId": "p", "neighborLevel": 40, "neighborBacklight": False}
    ]
    vendor["scheduledTemporaryScenes"] = [
        {
            "nodeAddress": 2,
            "sceneId": "s",
            "start": "2026-03-01T10:00",
            "end": "2026-03-01T11:00",
            "endSchedulerIndex": 1,
        }
    ]
    vendor["sequencerEntries"] = [
        {
            "address": 49152,
            "action": "scene",
            "profileId": "p",
            "weekdays": "MON",
            "start": 100,
            "end": 120,
            "startSchedulerIndex": 2,
            "endSchedulerIndex": 3,
        }
    ]
    vendor["subsceneConfigurations"] = [
        {
            "address": 2,
            "daliChannel": 0,
            "baseLightAfter": False,
            **{f"lightness{i}": i * 10 for i in range(1, 6)},
        }
    ]
    view = steinel.project(network)
    assert view["neighbors"] == [{"source": 49152, "target": 49154}]
    assert view["windows"][0]["end"] == "08:00:00"
    tags = [tag for tag, _ in lpcfg.records(b"".join(lpcfg.operational(network)))]
    assert [t for t in tags if t >= 15] == list(range(15, 21))
    vendor["sequencerEntries"][0]["endSchedulerIndex"] = 16
    with pytest.raises(ValueError):
        steinel.project(network)
    vendor["sequencerEntries"][0]["endSchedulerIndex"] = 3
    vendor["neighbors"][0]["neighborAddress"] = 49152
    with pytest.raises(ValueError):
        steinel.project(network)


def test_lpcfg_schema_one_remains_readable(network):
    import gzip
    import json
    from uuid import UUID

    import lpcfg

    raw = json.dumps(network).encode()
    secret, salt, nonce = os.urandom(24), os.urandom(16), os.urandom(12)
    header = lpcfg.HEADER.pack(
        b"LPCF", 1, 1, UUID(network["meshUUID"]).bytes, 9, salt, nonce
    )
    payload = b"".join(lpcfg.operational(network, 1)) + lpcfg.record(
        14, gzip.compress(raw)
    )
    blob = header + lpcfg.cipher(secret, salt).encrypt(nonce, payload, header)
    assert lpcfg.decode(blob, secret) == (raw, 9, [])


def test_gateway_stage_commit_readback(network, tmp_path):
    import hashlib
    import hmac
    import json

    import httpx

    import gateway_config as gw
    import lpcfg

    key = os.urandom(24)
    raw = json.dumps(network).encode()
    challenge = os.urandom(16).hex()
    device = "001122334455"
    info = {
        "phase": 0,
        "device": device,
        "revision": 0,
        "network": network["meshUUID"],
        "appIndex": 1,
        "capacity": 16384,
        "bytes": 0,
        "challenge": challenge,
    }
    staged = b""

    def handle(req):
        nonlocal staged
        action = req.url.path.split("/")[-1]
        if action == "import":
            staged = req.content
            assert req.headers["X-LP-SHA256"] == hashlib.sha256(staged).hexdigest()
        if action in ("commit", "import", "discard"):
            pair = hmac.digest(
                bytes.fromhex(network["appKeys"][0]["key"]),
                f"LPCF-pair-v1/{device}/{info['network']}".encode(),
                "sha256",
            )
            assert req.headers["X-LP-Proof"] == gw.proof(
                pair, challenge, hashlib.sha256(staged).hexdigest(), action
            )
        if action == "commit":
            info.update(phase=0, revision=1, bytes=len(staged))
        if action == "validate":
            info.update(phase=3, pending=1)
        if action == "export":
            return httpx.Response(200, content=staged)
        return httpx.Response(200, json=info)

    with httpx.Client(
        transport=httpx.MockTransport(handle), base_url="http://test"
    ) as client:
        preview = gw.stage(client, tmp_path, "test", raw, key)
        assert info["revision"] == 0 and lpcfg.decode(staged, key)[0] == raw
        with pytest.raises(gw.HTTPException):
            gw.finish(client, "test", "commit", b"incorrect")
        token = preview["token"].encode()
        assert gw.finish(client, "test", "commit", token)["verified"]
        with pytest.raises(gw.HTTPException):
            gw.finish(client, "test", "commit", token)
        assert next((tmp_path / "archives").glob("*.lpcfg")).read_bytes() == staged


def test_reconcile_independent_changes_conflict_and_stale_device(network):
    import json
    from copy import deepcopy

    vendor = network["steinel"]
    network["nodes"][0]["UUID"] = "07" * 16
    vendor["nodeInfos"][0]["defaultSceneNumber"] = 3
    vendor["profiles"] = [{"name": "P", "id": "p", "sceneNumber": 3}]
    vendor["addressProfiles"] = [{"address": 2, "profileId": "p"}]
    vendor["lightingSettings"] = [{"profileId": "p", "mainLightTime": 120}]
    vendor["brightnessSettings"] = [{"profileId": "p", "minAmbientLuxLevel": 20}]
    row = {
        "state": "confirmed",
        "uuid": "07" * 16,
        "field": "run_time",
        "address": 2,
        "before": 120000,
        "actual": 90000,
        "desired": 90000,
    }
    device = {
        "uuid": row["uuid"],
        "address": 2,
        "verified": True,
        "selected": True,
        "available": True,
        "uptime_ms": 100000,
        "stale_after_ms": 60000,
        "run_time_seen_ms": 98000,
        "threshold_seen_ms": 97000,
        "run_time": 90000,
        "threshold": 2000,
    }
    base = json.dumps(network).encode()
    incoming = deepcopy(network)
    incoming["steinel"]["brightnessSettings"][0]["minAmbientLuxLevel"] = 25
    incoming["unknown"] = True

    def compare():
        return steinel.reconcile(base, json.dumps(incoming).encode(), [device], [row])

    report, merged = compare()
    assert [r["status"] for r in report["fields"]] == ["incoming", "confirmed"]
    assert report["mergeable"] and not report["cloudWrite"]
    expected = deepcopy(incoming)
    expected["steinel"]["lightingSettings"][0]["mainLightTime"] = 90
    assert json.loads(merged) == expected
    device["run_time_seen_ms"] = 1
    assert compare()[1] is None
    device["run_time_seen_ms"] = 98000
    incoming["steinel"]["lightingSettings"][0]["mainLightTime"] = 75
    report, merged = compare()
    assert report["fields"][1]["status"] == "conflict" and merged is None
    incoming["meshUUID"] = "03" * 16
    with pytest.raises(ValueError):
        compare()


def test_preview_leader_rejects_shared_or_unbound_targets(network):
    import json
    from copy import deepcopy

    vendor = network["steinel"]
    vendor["presentAmbientLightLevelSensors"][0]["publicationGroupAddress"] = 49153
    vendor["presentAmbientLightLevelSensors"].append(
        {"nodeAddress": 6, "elementAddress": 6, "id": "two", "enabled": False}
    )
    vendor["nodeInfos"].append({"nodeAddress": 6, "groupAddress": 49152})
    models = network["nodes"][0]["elements"][0]["models"]
    models[0]["bind"] = [1]
    models[0]["publish"]["index"] = 1
    models.append({"modelId": "130F", "subscribe": ["C001"]})
    second = deepcopy(network["nodes"][0])
    second["unicastAddress"] = "0006"
    network["nodes"].append(second)
    target = second["elements"][0]["models"][0]

    def preview():
        return steinel.preview_leader(json.dumps(network).encode(), 6)

    with pytest.raises(ValueError):
        preview()
    del target["publish"]
    target["bind"] = []
    with pytest.raises(ValueError):
        preview()
    target["bind"] = [1]
    assert preview()["functions"][0]["leader"] == 6
    vendor["occupancySensors"] = [
        {"nodeAddress": 6, "elementAddress": 6, "enabled": True}
    ]
    with pytest.raises(ValueError):
        preview()
