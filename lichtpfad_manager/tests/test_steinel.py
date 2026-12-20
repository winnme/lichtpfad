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

    monkeypatch.setattr(server, "DATA", tmp_path)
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
        for selected, rev in ((raw, None), (blob, 1)):
            assert (await request("compare-copy", digest + selected)).json() == {
                "saved": 1,
                "selected": rev,
                "identical": True,
                "editable": 0,
                "count": 0,
            }
        changed = json.dumps(network | {"opaque": "private"}).encode()
        response = await request("compare-copy", digest + changed)
        assert response.json()["count"] == 1 and b"private" not in response.content
        foreign = json.dumps(network | {"meshUUID": "aa" * 16}).encode()
        for bad in (foreign, b"", blob[:-1]):
            assert (await request("compare-copy", digest + bad)).status_code == 422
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


@pytest.mark.parametrize("paired", [False, True])
def test_gateway_stage_commit_readback(network, tmp_path, paired):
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
    pairing = None
    root_key = bytes.fromhex(network["appKeys"][0]["key"])
    if paired:
        info.update(pairing=1, archiveOnly=True, appIndex=0)
        root_key = os.urandom(16)
        pairing = (b"LPP1" + bytes.fromhex(device + info["network"]) + root_key).hex()
    staged = b""

    def handle(req):
        nonlocal staged
        action = req.url.path.split("/")[-1]
        if action == "import":
            staged = req.content
            assert req.headers["X-LP-SHA256"] == hashlib.sha256(staged).hexdigest()
        if action in ("commit", "import", "discard"):
            pair = hmac.digest(
                root_key,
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
        if paired:
            for wrong in [
                None,
                "00" * 42,
                pairing[:8] + "ff" + pairing[10:],
                pairing[:20] + "ff" + pairing[22:],
            ]:
                with pytest.raises((gw.HTTPException, ValueError)):
                    gw.stage(client, tmp_path, "test", raw, key, pairing=wrong)
            with pytest.raises(gw.HTTPException):
                gw.stage(
                    client, tmp_path, "test", raw, key, profiles=True, pairing=pairing
                )
            assert not staged
        else:
            with pytest.raises(gw.HTTPException):
                gw.stage(
                    client, tmp_path, "test", raw, key, pairing=os.urandom(42).hex()
                )
        preview = gw.stage(client, tmp_path, "test", raw, key, pairing=pairing)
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


def test_area_preview_bound_to_active_archive(network, tmp_path):
    import hashlib
    import hmac
    import json
    import subprocess
    from copy import deepcopy
    from uuid import UUID

    import httpx
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from fastapi import HTTPException

    import gateway_config as gw
    import lpcfg

    vendor = network["steinel"]
    vendor["areas"] = [{"id": "a", "name": "Example"}]
    vendor["zones"] = [{"id": "z", "areaId": "a", "groupAddress": 49152}]
    vendor["nodeInfos"] = []
    vendor["occupancySensors"] = []
    vendor["presentAmbientLightLevelSensors"][0]["elementAddress"] = 5
    template = network["nodes"][0]
    network["nodes"] = []
    for address in (2, 6):
        vendor["nodeInfos"].append(
            {"nodeAddress": address, "zoneId": "z", "groupAddress": 49152}
        )
        vendor["occupancySensors"].append(
            {"nodeAddress": address, "elementAddress": address + 2, "enabled": True}
        )
        node = deepcopy(template)
        node.update(
            unicastAddress=f"{address:04x}",
            UUID=os.urandom(16).hex(),
            elements=[{"index": i, "models": []} for i in range(4)],
        )
        node["elements"][2]["models"] = [
            {"modelId": "1100", "subscribe": [], "publish": {"address": "C000"}}
        ]
        if address == 2:
            node["elements"][3]["models"] = template["elements"][0]["models"]
        network["nodes"].append(node)
    plain, preview = gw.area_plan(network)
    assert preview[0]["leader"] == 5 and preview[0]["motion"] == 2
    vendor["zones"].append({"id": "other", "areaId": "a", "groupAddress": 49152})
    with pytest.raises(ValueError):
        gw.area_plan(network)
    vendor["zones"].pop()
    root = Path(__file__).resolve().parents[2]
    binary = tmp_path / "areas"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            root / "esphome/components/steinel_mesh",
            root / "tests/lpcfg/areas.cpp",
            "-o",
            binary,
        ],
        check=True,
    )

    def verify(data, body):
        nodes = {steinel.address(n["unicastAddress"]): n for n in data["nodes"]}
        identities = b"".join(UUID(nodes[a]["UUID"]).bytes for a in (2, 6))
        subprocess.run([binary], input=identities + body, check=True)

    verify(network, plain)
    if os.getenv("LICHTPFAD_REFERENCE"):
        data = steinel.parse(Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes())
        verify(data, gw.area_plan(data)[0])
    secret = os.urandom(24)
    blob = lpcfg.encode(json.dumps(network).encode(), secret, 3)
    challenge = os.urandom(16)
    device = "001122334455"
    identity = network["meshUUID"]
    info = {
        "phase": 0,
        "device": device,
        "revision": 3,
        "network": identity,
        "appIndex": 1,
        "challenge": challenge.hex(),
        "areaFormat": 1,
        "bytes": len(blob),
    }
    saved = []

    def respond(req):
        action = req.url.path.split("/")[-1]
        if action == "info":
            return httpx.Response(200, json=info)
        if action == "export":
            return httpx.Response(200, content=blob)
        assert action == "areas" and req.method == "POST"
        body = req.content
        assert body[:16] == challenge and plain not in body and secret not in body
        context = (
            f"LPA1/{device}/{identity}/{hashlib.sha256(blob).hexdigest()}".encode()
        )
        key = hmac.digest(
            bytes.fromhex(network["appKeys"][0]["key"]), context, "sha256"
        )
        saved.append(AESGCM(key).decrypt(body[16:28], body[28:], challenge))
        if os.getenv("LICHTPFAD_PSA_ROOT"):
            psa = Path(os.environ["LICHTPFAD_PSA_ROOT"])
            component = root / "esphome/components/steinel_mesh"
            source = (component / "steinel_config.cpp").read_text()
            code = source[
                source.index("using Digest =") : source.index("bool read_digest(")
            ]
            code += source[source.index("bool mac(") : source.index("// All calls run")]
            code += source[
                source.index("using Sealed =") : source.index("}  // namespace\n")
            ]
            harness = (
                (root / "tests/lpcfg/psa.cpp")
                .read_text()
                .replace("// PRODUCTION_AREA_CODE", code)
            )
            executable = tmp_path / "psa"
            lib = next((psa / "lib").glob("*/libmbedcrypto.a"))
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-I",
                    psa / "include",
                    "-I",
                    root / "tests/lpcfg",
                    "-I",
                    component,
                    "-x",
                    "c++",
                    "-",
                    "-x",
                    "none",
                    lib,
                    "-o",
                    executable,
                ],
                input=harness.encode(),
                check=True,
            )
            uuids = b"".join(UUID(n["UUID"]).bytes for n in network["nodes"])
            subprocess.run(
                [executable],
                input=uuids + len(blob).to_bytes(4, "little") + blob + body,
                check=True,
            )
        with pytest.raises(InvalidTag):
            AESGCM(key).decrypt(body[16:28], body[28:], os.urandom(16))
        return httpx.Response(
            200,
            json={
                "savedAreas": 1,
                "revision": 3,
                "restartRequired": True,
                "bytes": len(blob),
            },
        )

    with httpx.Client(
        base_url="http://gateway", transport=httpx.MockTransport(respond)
    ) as client:

        def save(token):
            return gw.area_exchange(client, "test", "area-save", token, b"")

        with pytest.raises(ValueError):
            gw.area_exchange(client, "test", "area-preview", b"", os.urandom(24))
        result = gw.area_exchange(client, "test", "area-preview", b"", secret)
        assert result["areas"] == preview and not saved
        with pytest.raises(HTTPException):
            save(b"bad")
        token = result["token"].encode()
        assert save(token)["restartRequired"] and saved == [plain]
        with pytest.raises(HTTPException):
            save(token)


@pytest.mark.skipif(not os.getenv("LICHTPFAD_REFERENCE"), reason="private reference")
def test_area_reference_matches_esp_import_and_selection(tmp_path):
    import runpy
    import subprocess

    import gateway_config as gw

    root = Path(__file__).resolve().parents[2]
    imports = runpy.run_path(str(root / "tests/test_backup_import.py"))
    parser = imports["parser"]
    program = (
        parser["PREFIX"]
        + parser["PARSER"]
        + imports["stub"]
        + imports["method"]
        + r"""
#include "lpcfg_areas.h"
int main() {
  std::string input((std::istreambuf_iterator<char>(std::cin)),{});
  auto split=input.find('\0');
  assert(split!=std::string::npos);
  std::string raw=input.substr(0,split);
  esp_partition_t partition{&raw};
  BackupBody body{&partition,raw.size()};
  SteinelMesh gateway;
  SteinelMesh::StoredConfig config;
  SteinelMesh::StoredAddressPolicy policy;
  protocol::Catalog catalog;
  std::array<uint8_t,16> key{};
  std::string error;
  auto import = [&] {return gateway.parse_backup_(body,0,0,config,key,policy,catalog,error);};
  if (!import()) { std::cerr << error << std::endl; return 2; }
  gateway.catalog_=catalog;
  gateway.catalog_valid_=true;
  for (size_t i=0;i<catalog.count;++i) {
    auto &node=gateway.catalog_.nodes[i];
    node.selected=node.address==2 || node.address==6;
  }
  catalog = protocol::Catalog{};  // A fresh staging catalog for each import.
  if (!import()) { std::cerr << error << std::endl; return 2; }
  bootstrap::Plan setup;
  auto start=input.find("LPM1",split+1);
  assert(start!=std::string::npos);
  assert(bootstrap::decode(reinterpret_cast<const uint8_t *>(input.data()+start),input.size()-start,config.mesh_uuid,setup));
  assert(setup.app_key==config.app_key && setup.net_key==config.net_key && setup.catalog.count==catalog.count);
  for(size_t i=0;i<catalog.count;++i){
    const auto &a=catalog.nodes[i],&b=setup.catalog.nodes[i];
    assert(a.address==b.address && a.uuid==b.uuid && a.device_key==b.device_key && a.scene==b.scene);
    assert(!b.selected && a.element_count==b.element_count && a.company_id==b.company_id && a.product_id==b.product_id);
    for(size_t j=0;j<a.element_count;++j){
      assert(a.elements[j].capabilities==b.elements[j].capabilities);
      assert(a.elements[j].sensor_group==b.elements[j].sensor_group);
    }
  }
  areas::Plan plan;
  assert(areas::decode(reinterpret_cast<const uint8_t *>(input.data()+split+1),
                       start-split-1,catalog,plan));
  assert(plan.count==1 && plan.entries[0].group==0xc000);
  const auto &area=plan.entries[0];
  assert(area.lux_node<catalog.count);
  assert(catalog.nodes[area.lux_node].address+area.lux_offset==5);
  assert(area.motion_group==0xc000 && area.lux_group==0xc001);
}
"""
    )
    executable = tmp_path / "reimport"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-fsanitize=address,undefined",
            "-I",
            root / "esphome/components/steinel_mesh",
            "-x",
            "c++",
            "-",
            "-o",
            executable,
        ],
        input=program.encode(),
        check=True,
    )
    raw = Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
    plain, _ = gw.area_plan(steinel.parse(raw))
    import mesh_setup

    setup = mesh_setup.encode(steinel.parse(raw), 0x1901)
    subprocess.run([executable], input=raw + b"\0" + plain + setup, check=True)


def test_live_reference_key_free_and_matching(network, tmp_path):
    import io
    import json

    import live_reference
    import lpcfg

    node = network["nodes"][0]
    node["UUID"] = "05" * 16
    vendor = network["steinel"]
    vendor["nodeInfos"][0]["zoneId"] = "z"
    vendor["areas"] = [{"id": "a", "name": "Courtyard"}]
    vendor["zones"] = [{"id": "z", "areaId": "a", "groupAddress": 49152}]
    secret = os.urandom(24)
    blob = lpcfg.encode(json.dumps(network).encode(), secret, 3)

    def install(password):
        live_reference.install(
            io.BytesIO(len(password).to_bytes(2, "little") + password + blob), tmp_path
        )

    with pytest.raises(ValueError):
        install(os.urandom(24))
    assert not list(tmp_path.iterdir())
    install(secret)
    path = tmp_path / "reference.json"
    assert path.stat().st_mode & 0o077 == 0
    plan = json.loads(path.read_text())
    for key in [
        node["deviceKey"],
        network["appKeys"][0]["key"],
        network["netKeys"][0]["key"],
    ]:
        assert key not in path.read_text()
    devices = [{"address": 2, "uuid": node["UUID"], "selected": True}]
    status = {"network": network["meshUUID"], "revision": 3, "bytes": len(blob)}
    result = live_reference.match(plan, status, devices)
    assert result["zones"][0]["members"][0]["leader"] == 2
    assert node["UUID"] not in json.dumps(result)
    for changed in [{"network": "other"}, {"revision": 4}, {"bytes": 42}]:
        assert live_reference.match(plan, status | changed, devices) == {
            "error": "archive"
        }
    for changed in [
        [],
        devices * 2,
        [dict(devices[0], uuid="06" * 16)],
        [dict(devices[0], selected=False)],
    ]:
        assert live_reference.match(plan, status, changed) == {"error": "identity"}


@pytest.mark.skipif(not os.getenv("LICHTPFAD_REFERENCE"), reason="private reference")
def test_live_reference_real_roles_and_profiles():
    import live_reference
    import lpcfg

    raw = Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
    password = os.urandom(32)
    plan = live_reference.reference(lpcfg.encode(raw, password), password)
    (zone,) = plan["zones"]
    assert zone["group"] == 0xC000 and zone["controlGroups"] == [0xC001]
    assert sorted(
        (m["address"], m["leader"], m["motion"]) for m in zone["members"]
    ) == [(2, 5, [4]), (6, None, [8])]
    assert sorted(p["address"] for p in zone["profiles"]) == [2, 6, 0xC000]


def test_editor_revision_keeps_original_and_rejects_conflicts(network, tmp_path):
    import json

    import editor
    import lpcfg

    raw = json.dumps(network).encode()
    secret = os.urandom(24)
    model = editor.model(raw, 1)
    first = model.pop("fields")[0]
    change = {"index": 0, "before": first["value"], "after": "B"}
    patch = dict(**model, changes=[change])

    def revise(patch):
        body = json.dumps(patch).encode()
        return editor.revise(
            tmp_path, secret, len(body).to_bytes(4, "little") + body + raw
        )

    for bad in [
        dict(patch, source=""),
        dict(patch, revision="2"),
        dict(patch, changes=[change, change]),
        *[
            dict(patch, changes=[dict(change, **edit)])
            for edit in [
                {"index": -1},
                {"after": True},
                {"after": ""},
                {"after": "\n"},
                {"after": "a" * 65},
                {"before": "Z"},
                {"index": False},
                {"path": "netKeys"},
            ]
        ],
    ]:
        with pytest.raises(ValueError):
            revise(bad)
    assert not list(tmp_path.iterdir())
    draft = revise(patch)
    versions = {
        rev: data
        for data, rev, _ in [
            lpcfg.decode(path.read_bytes(), secret)
            for path in (tmp_path / "archives").glob("*.lpcfg")
        ]
    }
    assert versions[1] == raw and versions[2] == lpcfg.decode(draft, secret)[0]
    network["nodes"][0]["name"] = "B"
    assert steinel.parse(versions[2]) == network


@pytest.mark.skipif(not os.getenv("LICHTPFAD_REFERENCE"), reason="private reference")
def test_editor_reference_profile_and_roles_round_trip(tmp_path):
    import json

    import editor
    import lpcfg

    raw = Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
    secret = os.urandom(32)
    source = lpcfg.encode(raw, secret, 7)
    model = editor.model(raw, 7)
    fields = model.pop("fields")
    values = {
        "main": 90,
        "base": 15,
        "lux": 30,
        "seconds": 180,
        "baseSeconds": 360,
        "mode": "SEMI",
        "constant": True,
        "leader": 9,
        "motion": False,
    }
    changes = []
    for field, new in values.items():
        i = next(i for i, f in enumerate(fields) if f["field"] == field)
        changes.append({"index": i, "before": fields[i]["value"], "after": new})
    for value in [True, 101, -1, 0.5, "100"]:
        with pytest.raises(ValueError):
            editor.apply(raw, 7, dict(**model, changes=[dict(changes[0], after=value)]))
    body = json.dumps(dict(**model, changes=changes)).encode()
    blob = editor.revise(
        tmp_path, secret, len(body).to_bytes(4, "little") + body + source
    )
    new, rev, extensions = lpcfg.decode(blob, secret)
    assert lpcfg.original(new, extensions) == raw and len(blob) < 16384
    assert rev == 8
    assert source in [p.read_bytes() for p in (tmp_path / "archives").iterdir()]
    view = steinel.project(steinel.parse(new))
    assert view["functions"][0]["leader"] == 9
    assert sum(s["enabled"] for s in view["sensors"] if s["kind"] == "motion") == 1
    assert all(
        view["profiles"][0][k] == v
        for k, v in values.items()
        if k not in ("leader", "motion")
    )
    assert view["profiles"][1:] == steinel.project(steinel.parse(raw))["profiles"][1:]


def test_editor_advanced_windows_min_max_and_unknown_values(network):
    import json

    import editor

    v = network["steinel"]
    v["profiles"] = [{"name": "First", "id": "p", "sceneNumber": 1}]
    v["addressProfiles"] = [{"address": 2, "profileId": "p"}]
    v["brightnessSettings"] = [
        {
            "profileId": "p",
            "operationTime": False,
            "startOperationTime": "17:00:00",
            "endOperationTime": "08:00:00",
            "minLightLevel": 10,
            "maxLightLevel": 90,
            "extension": [3, True, None],
        }
    ]
    raw = json.dumps(network).encode()
    m = editor.model(raw, 1)
    fields = m.pop("fields")

    def update(**values):
        changes = [
            {"index": i, "before": f["value"], "after": values[f["field"]]}
            for i, f in enumerate(fields)
            if f["field"] in values
        ]
        return editor.apply(raw, 1, dict(**m, changes=changes))

    for edit in [
        {"minLightLevel": 91},
        {"maxLightLevel": 0},
        {"operationTime": 1},
        {"startOperationTime": "25:00:00"},
        {"operationTime": True, "endOperationTime": "17:00:00"},
    ]:
        with pytest.raises(ValueError):
            update(**edit)
    valid = {
        "operationTime": True,
        "startOperationTime": "19:30:00",
        "minLightLevel": 92,
        "maxLightLevel": 98,
    }
    v["brightnessSettings"][0].update(valid)
    assert steinel.parse(update(**valid)) == network


def test_original_embedded_revisions_separate_downloads_and_invalid_origin(network):
    import json

    import editor
    import lpcfg
    import portable

    original = json.dumps(network, indent=2).encode() + b"\n"
    network["nodes"][0]["name"] = "Edited"
    raw = json.dumps(network).encode()
    secret = os.urandom(24)
    unknown = [(0x8101, b"other"), (0xFF00, b"one"), (0xFF00, b"two")]
    extensions = lpcfg.preserve_original(original, unknown)
    assert lpcfg.preserve_original(raw, extensions) == extensions
    assert extensions[:-1] == unknown
    assert lpcfg.original(raw, extensions) == original
    blob = lpcfg.encode(raw, secret, 2, extensions)
    assert portable.convert("original", secret, blob, []).body == original
    assert portable.convert("current", secret, blob, []).body == raw
    delta = portable.convert("preview", secret, blob, [])["differences"]
    assert delta["count"] == 1 and delta["fields"][0]["after"] == "Edited"
    assert editor.differences(raw, raw) is None
    network["meshUUID"] = "55" * 16
    with pytest.raises(ValueError):
        lpcfg.original(json.dumps(network).encode(), extensions)
    with pytest.raises(ValueError):
        lpcfg.original(raw, extensions + extensions)
    with pytest.raises(OSError):
        lpcfg.original(raw, [(lpcfg.ORIGIN, b"LPO1broken")])


def test_recovery_bundle_authenticates_all_components(network):
    import json
    import zlib

    import lpcfg
    import recovery

    password = b"synthetic archive only"
    raw = json.dumps(network).encode()
    archive = lpcfg.encode(raw, password, 4)
    value = "aa" * 27
    rows = [[80, value, zlib.crc32(value.encode())]]
    record = {
        "archive": archive.hex(),
        "revision": 4,
        "device": "01" * 6,
        "network": network["meshUUID"],
        "configuration": {"profiles": [], "neighbors": []},
        "editor": {
            "version": 1,
            "records": rows,
            "crc": zlib.crc32(json.dumps(rows, separators=(",", ":")).encode()),
        },
    }
    bundle = recovery.seal(record, password)
    assert archive not in bundle
    assert recovery.unpack(bundle, password) == (record, raw)
    with pytest.raises(ValueError):
        recovery.unpack(bundle[:-1] + bytes([bundle[-1] ^ 1]), password)
    with pytest.raises(ValueError):
        recovery.unpack(bundle, b"wrong test phrase")
    with pytest.raises(ValueError):
        recovery.seal(record | {"revision": 7}, password)
    record["editor"]["crc"] += 1
    with pytest.raises(ValueError):
        recovery.seal(record, password)


def test_roster_transfer_only_reviewed_compatible_individual_profile(network):
    import copy
    import json

    import roster

    network["nodes"][0].update(UUID="07" * 16, cid="0563", pid="1B57")
    network["nodes"][0]["elements"][0]["models"].extend(
        [{"modelId": m, "bind": [1], "subscribe": []} for m in ("130F", "1310")]
    )
    vendor = network["steinel"]
    vendor["profiles"] = [{"name": "Bed", "id": "p", "sceneNumber": 1}]
    vendor["addressProfiles"] = [{"address": 2, "profileId": "p"}]
    vendor["lightingSettings"] = [{"profileId": "p", "mainLightLevel": 90}]
    new = copy.deepcopy(network)
    new["nodes"][0].update(UUID="08" * 16, unicastAddress="0005", deviceKey="09" * 16)
    v = new["steinel"]
    v["nodeInfos"][0]["nodeAddress"] = 5
    v["presentAmbientLightLevelSensors"][0].update(nodeAddress=5, elementAddress=5)
    v["addressProfiles"][0]["address"] = 5
    v["lightingSettings"][0]["mainLightLevel"] = 10

    def compare():
        return roster.compare(
            json.dumps(network).encode(), json.dumps(new).encode(), 2, 5
        )

    report, updated = compare()
    assert report["changes"] == [
        {"before": 10, "after": 90, "field": "main", "scene": 1}
    ]
    assert "deviceKey" not in json.dumps(report)
    parsed = steinel.parse(updated)
    assert parsed["nodes"] == new["nodes"]
    assert parsed["steinel"]["lightingSettings"] == vendor["lightingSettings"]
    new["nodes"][0]["elements"][0]["models"][0]["bind"] = [1]
    with pytest.raises(ValueError):
        compare()
    del new["nodes"][0]["elements"][0]["models"][0]["bind"]
    for subject in (network, new):
        subject["nodes"][0]["elements"][0]["models"][-1]["bind"] = []
    assert not roster.compare(json.dumps(network).encode(), json.dumps(new).encode())[
        0
    ]["pairs"]
    with pytest.raises(ValueError):
        compare()
    for subject in (network, new):
        subject["nodes"][0]["elements"][0]["models"][-1]["bind"] = [1]
    new["nodes"][0]["pid"] = "1B58"
    with pytest.raises(ValueError):
        compare()
    new["nodes"][0]["pid"] = "1B57"
    new["partial"] = True
    with pytest.raises(ValueError):
        compare()
    del new["partial"]
    retained = copy.deepcopy(network)
    retained["nodes"][0]["elements"][0]["models"][0]["bind"] = [1]
    change, _ = roster.compare(
        json.dumps(network).encode(), json.dumps(retained).encode()
    )
    assert change["bindings"] == [
        {"element": 0, "address": 2, "model": "1100", "before": (), "after": (1,)}
    ]
    new["nodes"][0]["deviceKey"] = "04" * 16
    with pytest.raises(ValueError):
        compare()
    new["nodes"][0]["deviceKey"] = "09" * 16
    new["netKeys"][0]["key"] = "0a" * 16
    with pytest.raises(ValueError):
        compare()


def test_bindings_preserve_key_zero_and_omit_key_material(network):
    import portable

    model = network["nodes"][0]["elements"][0]["models"][0]
    model.update(modelId="05631001", bind=[0])
    row = portable.bindings(network)[0]
    assert row == {
        "node": 2,
        "element": 2,
        "model": "05631001",
        "keys": [0],
        "uuid": None,
    }
    model["bind"] = ["bad"]
    with pytest.raises(ValueError):
        portable.bindings(network)


def test_directed_neighbors_and_brightness_roundtrip(network):
    import json
    from uuid import UUID

    import editor
    import lpcfg

    vendor = network["steinel"]
    vendor["groupInfos"].append({"groupAddress": 49154})
    for g in vendor["groupInfos"]:
        g.update(
            networkUuid=network["meshUUID"],
            brightnessIndependentNeighborGroupFunction=False,
        )
    vendor["profiles"] = [{"id": "p", "name": "Day", "sceneNumber": 1}]
    vendor["addressProfiles"] = [{"profileId": "p", "address": 2}]
    vendor["neighborSettings"] = [
        {"profileId": "p", "neighborLevel": 0, "neighborBacklight": False}
    ]

    def change(data, values):
        raw = json.dumps(data).encode()
        model = editor.model(raw, 1)
        fields = model.pop("fields")
        changes = []
        for key, value in values.items():
            i = next(i for i, f in enumerate(fields) if f["field"] == key)
            changes.append({"index": i, "before": fields[i]["value"], "after": value})
        return editor.apply(raw, 1, model | {"changes": changes})

    raw = change(
        network,
        {
            "neighbor": True,
            "independent": True,
            "neighborLevel": 45,
            "neighborBacklight": True,
        },
    )
    password = os.urandom(24)
    result = steinel.parse(lpcfg.decode(lpcfg.encode(raw, password), password)[0])
    (edge,) = result["steinel"]["neighbors"]
    assert UUID(edge["id"]).version == 4 and edge["networkUuid"] == network["meshUUID"]
    assert steinel.project(result)["neighbors"] == [{"source": 49152, "target": 49154}]
    assert result["steinel"]["neighborSettings"][0]["neighborLevel"] == 45
    assert result["steinel"]["groupInfos"][0][
        "brightnessIndependentNeighborGroupFunction"
    ]
    assert not steinel.parse(change(result, {"neighbor": False}))["steinel"][
        "neighbors"
    ]
    with pytest.raises(ValueError):
        change(network, {"neighborLevel": 101})
