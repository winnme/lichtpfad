import asyncio
import json
import zlib

import httpx
import pytest
from fastapi import HTTPException

import administration as a
import server

IDENTITY = {
    "network": "12" * 16,
    "device": "01" * 6,
    "pairing": 1,
    "revision": 3,
    "phase": 0,
    "archive": True,
    "bytes": 100,
}
ITEM = {
    "host": "192.168.10.3",
    "username": "lp-manager",
    "password": "x" * 64,
    "project": "Home",
    "network": "LAN",
}


def test_admin_roles_and_encrypted_pairing(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "managed", [ITEM])
    monkeypatch.setattr(server, "fetch", lambda *args: IDENTITY)
    (tmp_path / "options.json").write_text(
        json.dumps(
            {
                "roles": [
                    {"user_id": "a", "role": "admin"},
                    {"user_id": "b", "role": "operator"},
                ]
            }
        )
    )

    async def exercise():
        transport = httpx.ASGITransport(app=server.app, client=("172.30.32.2", 1234))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test", headers={"X-Steinel": "1"}
        ) as c:
            path = "/api/0/admin"
            assert (await c.get(path)).json()["role"] == "viewer"
            assert (await c.post(path, json={})).status_code == 403
            assert (await c.get("/api/0/snapshot/1/configuration")).status_code == 403
            c.headers["x-remote-user-id"] = "b"
            assert (await c.post(path, json={})).status_code == 403
            assert (await c.post("/api/0/scan", json={})).is_success
            c.headers["x-remote-user-id"] = "a"
            assert (await c.get("/api/0/audit")).status_code == 200
            settings = (await c.get(path)).json()["settings"]
            secret = (
                b"LPP1".hex() + IDENTITY["device"] + IDENTITY["network"] + "da" * 16
            )
            net = server.gateway(0)[1]
            settings.update(project="Garden", archive_pairing=secret, https=True)
            assert (await c.post(path, json=settings)).is_success
            assert server.gateway(0)[1] == net
            assert server.gateway(0)[0]["archive_pairing"] == secret
            assert secret not in (await c.get(path)).text
            log = await c.get("/api/0/audit")
            assert secret not in log.text and log.json()[0][-1] == 200
            assert any(row[-1] == 403 for row in log.json())
            assert (
                await c.get("/api/0/audit", headers={"x-remote-user-id": "b"})
            ).status_code == 403
            with server.database() as db:
                assert secret not in "".join(db.iterdump())
            with server.gateway_config.client_connection(
                server.gateway(0)[0]
            ) as client:
                assert client.base_url.scheme == "https"
            assert (
                await c.post(path, json=settings | {"archive_pairing": ""})
            ).is_success
            assert not (await c.get(path)).json()["paired"]

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("resource", "fields"),
    [
        (
            "groups",
            {
                "action": "save",
                "index": 1,
                "revision": 4,
                "roles": "0" * 16,
                "name": "A",
            },
        ),
        (
            "scenes",
            {"action": "create", "index": 2, "revision": 4, "targets": 3, "value": 10},
        ),
        ("schedules", {"index": 3, "remove": 1}),
        ("remove", {"address": 7, "uuid": "ab" * 16}),
    ],
)
def test_editor_binds_review_to_user_gateway_and_time(resource, fields, monkeypatch):
    writes = []
    identity = IDENTITY.copy()

    def fetch(item, path, values=None):
        if path.endswith("status"):
            return identity
        if not values:
            return {"mode": "local"}
        if values.get("action") == "remove-preview":
            return fields | {"id": 123}
        if values.get("preview"):
            return {"token": 123}
        writes.append(values)

    def review():
        return a.preview(
            ITEM, "x", a.Edit(resource=resource, fields=fields), fetch, "one"
        )["token"]

    def submit(token, user="one"):
        return a.confirm(ITEM, "x", token, fetch, user)

    token = review()
    with pytest.raises(HTTPException):
        submit(token, "two")
    identity["device"] = "changed"
    with pytest.raises(HTTPException):
        submit(token)
    token = review()
    with monkeypatch.context() as m:
        m.setattr(a.time, "monotonic", lambda: float("inf"))
        with pytest.raises(HTTPException):
            submit(token)
    assert not writes
    token = review()
    submit(token)
    with pytest.raises(HTTPException):
        submit(token)
    assert len(writes) == 1 and writes[0]["confirm"] == fields.get("uuid", 123)


def test_disallow_imported_removal_and_client_confirmation():
    with pytest.raises(HTTPException):
        a.validate(a.Edit(resource="groups", fields={"index": 1, "confirm": 123}))
    with pytest.raises(HTTPException):
        a.preview(
            ITEM,
            "x",
            a.Edit(resource="remove", fields={"address": 7, "uuid": "ab" * 16}),
            lambda *_: IDENTITY | {"mode": "imported"},
            "one",
        )


def test_encrypted_snapshot_retention_and_crc(tmp_path, monkeypatch):
    monkeypatch.setattr(a.gateway_config, "export", lambda _: b"LPCF" + bytes(96))
    data = "a" * 54
    record = [80, data, zlib.crc32(data.encode())]

    def fetch(item, path):
        if path.endswith("status"):
            return IDENTITY
        return {"version": 1, "records": [record] if path.endswith("=80") else []}

    for _ in range(8):
        name = a.backup(tmp_path, "net", ITEM, fetch, {"profiles": []})
    assert len(a.backups(tmp_path, "net")) == 7
    assert data.encode() not in (a.backup_folder(tmp_path, "net") / name).read_bytes()
    assert a.snapshot(tmp_path, "net", name)["editor"]["records"] == [record]
    record[-1] += 1
    with pytest.raises(HTTPException):
        a.backup(tmp_path, "net", ITEM, fetch, {})


def test_release_rechecks_exact_asset_and_factory_lock(monkeypatch):
    info = {
        "locked": True,
        "version": "3.2.0",
        "size": 1000,
        "prefix": "lichtpfad-esp32-c3-gateway-v",
    }
    name = info["prefix"] + "3.2.1-ota.bin"
    asset = {
        "name": name,
        "size": 900,
        "browser_download_url": "https://github.com/winnme/lichtpfad/releases/download/v3.2.1/"
        + name,
        "digest": "sha256:" + "a" * 64,
    }

    def latest(url, **kwargs):
        return a.httpx.Response(
            200,
            request=a.httpx.Request("GET", url),
            json={
                "draft": False,
                "prerelease": False,
                "tag_name": "v3.2.1",
                "assets": [asset],
            },
        )

    monkeypatch.setattr(a.httpx, "get", latest)

    def fetch(item, path):
        return IDENTITY if path.endswith("status") else info

    edit = a.Edit(resource="release", fields={})
    with pytest.raises(HTTPException):
        a.preview(ITEM, "x", edit, fetch, "admin")
    info["locked"] = False
    token = a.preview(ITEM, "x", edit, fetch, "admin")["token"]
    asset["digest"] = "sha256:" + "b" * 64
    with pytest.raises(HTTPException):
        a.confirm(ITEM, "x", token, fetch, "admin")
    asset["browser_download_url"] = "https://example.invalid/"
    with pytest.raises(HTTPException):
        a.preview(ITEM, "x", edit, fetch, "admin")


def test_neighbor_subscription_steps_preserve_roles_and_require_readback():
    edge = {"origin": 49152, "target": 49153}
    member = {"id": 1, "verified": True, "lc": [], "publication": 49152, "address": 7}
    groups = [["a", 49152, "1100000000000000"], ["b", 49153, "0400000000000000"]]
    mesh = {"busy": 0, "revision": 7, "groups": groups, "members": [member]}

    def step():
        return a.neighbor_steps(mesh, [edge])[0]

    groups[0][2] = step()["fields"]["roles"]
    assert groups[0][2] == "1300000000000000"
    assert step()["fields"] == {
        "revision": 7,
        "index": 0,
        "model": 3,
        "node": 1,
        "action": "apply",
    }
    member["lc"] = [49152]
    assert step()["state"] == "confirmed"
    member["publication"] = 0
    assert step()["state"] == "missing-publication"


def test_lc_audit_preserves_previous_zero_and_separates_replacements(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "gateway", lambda _: ({}, "net"))
    device = {"uuid": "first", "element": 2, 46: 0}
    monkeypatch.setattr(server, "observed", lambda *_: device)
    assert server.inspect_lc(0, 2, 46)["previous"] is None
    device[46] = 255
    assert server.inspect_lc(0, 2, 46)["previous"] == 0
    device["uuid"] = "next"
    assert server.inspect_lc(0, 2, 46)["previous"] is None


@pytest.mark.anyio
async def test_https_transition_checks_identity_and_hides_secrets(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "managed", [ITEM])
    (tmp_path / "options.json").write_text("{}")
    monkeypatch.setattr(
        server,
        "fetch",
        lambda item, _: (
            IDENTITY if not item.get("https") else IDENTITY | {"device": "aa" * 6}
        ),
    )
    transport = httpx.ASGITransport(app=server.app, client=("172.30.32.2", 1234))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"X-Steinel": "1"}
    ) as c:
        path = "/api/0/admin"
        response = await c.get(path)
        assert "object-src 'none'" in response.headers["content-security-policy"]
        assert response.headers["referrer-policy"] == "no-referrer"
        settings = response.json()["settings"]
        assert (await c.post(path, json=settings | {"https": True})).status_code == 409
        assert not server.gateway(0)[0].get("https")
        invalid = await c.post(
            path, json=settings | {"archive_pairing": "private-record"}
        )
        assert invalid.status_code == 422 and "private-record" not in invalid.text
        assert (
            await c.get(
                path, headers=[("x-remote-user-id", "a"), ("x-remote-user-id", "b")]
            )
        ).status_code == 403


def test_certificate_requires_tls_and_rejects_invalid_pem():
    for https in (False, True):
        with pytest.raises(ValueError):
            a.gateway_config.client_connection(
                ITEM | {"https": https, "certificate": "broken"}
            )


def test_private_tls_pins_device_and_address(tmp_path):
    import datetime
    import ipaddress
    import ssl

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, ITEM["host"])])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - datetime.timedelta(minutes=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address(ITEM["host"]))]
            ),
            False,
        )
        .sign(key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM)
    (tmp_path / "test.pem").write_bytes(
        pem
        + key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(tmp_path / "test.pem")

    def handshake(host):
        with a.gateway_config.client_connection(
            ITEM | {"https": True, "certificate": pem.decode()}
        ) as client:
            context = client._transport._pool._ssl_context
            a_in, b_in = ssl.MemoryBIO(), ssl.MemoryBIO()
            first = context.wrap_bio(a_in, b_in, server_hostname=host)
            second = server_context.wrap_bio(b_in, a_in, server_side=True)
            for _ in range(8):
                try:
                    first.do_handshake()
                    second.do_handshake()
                    return
                except ssl.SSLWantReadError:
                    try:
                        second.do_handshake()
                    except ssl.SSLWantReadError:
                        pass
            pytest.fail("Handshake stalled")

    handshake(ITEM["host"])
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake("192.168.10.4")


def test_vendor_drift_raw_read_and_stale_pin(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "gateway", lambda _: ({}, "net"))
    monkeypatch.setattr(server.time, "sleep", lambda _: None)
    node = {
        "verified": True,
        "available": True,
        "selected": True,
        "uuid": "first",
        "address": 2,
        "pending_controls": False,
        "models": [
            {"element": 3, "company": 0x0563, "model": 0x1001, "imported_app_key": 0}
        ],
    }
    job = {
        "id": 4,
        "address": 3,
        "model": "1001",
        "property": 7,
        "state": "value",
        "raw": "0000",
    }

    def fetch(item, path, values=None):
        if path == "/api/v2/devices":
            return {"nodes": [node]}
        if values:
            assert path == "/api/v2/properties/read" and values == {
                "model": "1001",
                "address": 3,
                "property": 7,
            }
        return job

    monkeypatch.setattr(server, "fetch", fetch)
    assert server.vendor_read(0, 2, 7)["actual"] == "0000"
    target = server.Baseline(uuid="first", element=3, actual="0000")
    server.pin(0, "vendor", 7, target)
    job["raw"] = "01"
    assert server.vendor_read(0, 2, 7)["drift"]
    with pytest.raises(HTTPException):
        server.pin(0, "vendor", 7, target)
    job["model"] = "1310"
    with pytest.raises(HTTPException):
        server.vendor_read(0, 2, 7)
    with pytest.raises(HTTPException):
        server.vendor_read(0, 2, 36)
    with pytest.raises(HTTPException):
        server.lc_job({}, 3, 7, {"value": 1}, vendor=True)


def test_monitor_outage_rollover_restart_and_damaged_backup(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(server, "DATA", tmp_path)
    item = ITEM | {"net": "net"}
    monkeypatch.setattr(server, "selected", lambda _: item)
    health = {
        "uptimeMs": 0xFFFFFF00,
        "heapFreeMin": 24000,
        "httpStackFreeMin": 2100,
        "allocationFailures": 0,
    }
    monkeypatch.setattr(server, "fetch", lambda *_: health)
    server.monitor(item, 0)
    server.monitor(item, 30)
    server.monitor(item | {"host": ""}, 300)
    health["uptimeMs"] = 599744
    server.monitor(item, 600)
    health["uptimeMs"] = 1000
    server.monitor(item, 900)
    folder = a.backup_folder(tmp_path, "net")
    folder.mkdir(parents=True)
    name = "1" * 19
    (folder / name).write_bytes(a.protect(tmp_path, "snapshot/net", raw=b"{}")[:-1])
    request = SimpleNamespace(state=SimpleNamespace(role="admin"))
    report = server.resilience(0, request)
    assert report["samples"] == 4 and report["offline"] == report["restarts"] == 1
    assert report["copies"] == {name: False}
    request.state.role = "viewer"
    with pytest.raises(HTTPException):
        server.resilience(0, request)


def test_live_binding_precedes_import():
    assert server.bound({"live_bound": True, "imported_app_key": None})
    assert not server.bound({"live_bound": False, "imported_app_key": 0})
    assert server.bound({"imported_app_key": 0})
    assert not server.bound({})


def test_complete_property_catalog_validates_width_and_job(monkeypatch):
    monkeypatch.setattr(server.time, "sleep", lambda _: None)
    command = {}

    def fetch(item, path, values=None):
        if values:
            assert path == "/api/v2/properties/read"
            command.update(values)
            return {"id": 5}
        field = command["property"]
        width = (
            32
            if command["model"] == "1001"
            else 4
            if field in range(50, 54)
            else (server.lc_maximum(field).bit_length() + 7) // 8
        )
        return command | {"id": 5, "state": "value", "raw": "00" * width}

    monkeypatch.setattr(server, "fetch", fetch)
    for field in range(43, 61):
        assert server.lc_job({}, 3, field)[0] == 0
    for field in range(1, 56):
        if 36 <= field <= 38:
            with pytest.raises(HTTPException):
                server.lc_job({}, 3, field, vendor=True)
        else:
            assert server.lc_job({}, 3, field, vendor=True)[0] == "00" * 32


@pytest.mark.parametrize(
    "failure", ["none", "timeout", "uuid", "restart", "drift", "target"]
)
def test_restore_bound_single_use_stops_on_change(tmp_path, monkeypatch, failure):
    from types import SimpleNamespace

    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "gateway", lambda _: ({}, "net"))
    monkeypatch.setattr(server.time, "sleep", lambda _: None)
    uid = "d" * 32
    node = {
        "address": 2,
        "element": 3,
        "uuid": uid,
        "uptime_ms": 400,
        "selected": True,
        "available": True,
        "verified": True,
        "pending_controls": 0,
        "models": [
            {"model": 0x1310, "element": 3, "company": None, "imported_app_key": 0}
        ],
    }
    monkeypatch.setattr(server, "fetch", lambda *_: {"nodes": [node]})
    for field in [46, 47]:
        server.sample("net", node, field, 0, "lc")
        server.pin(0, "lc", field, server.Baseline(uuid=uid, element=3, actual=0))
        server.sample("net", node, field, 10, "lc")
    request = SimpleNamespace(headers={"x-remote-user-id": "a"})
    command = server.RestoreBatch(address=2, uuid=uid, element=3, fields=[46, 47])
    plan = server.restore_plan(0, command, request)
    token = plan["token"]
    writes = []

    def job(item, element, field, write=None):
        if write:
            writes.append(field)
            if failure == "timeout":
                raise HTTPException(504)
            return write["value"], 6
        return (11 if failure == "drift" else 10), 5

    monkeypatch.setattr(server, "lc_job", job)
    if failure == "uuid":
        node["uuid"] = "a" * 32
    if failure == "restart":
        node["uptime_ms"] = 10
    if failure == "target":
        server.pin(0, "lc", 46, server.Baseline(uuid=uid, element=3, actual=10))
    with pytest.raises(HTTPException):
        server.restore_step(0, token, SimpleNamespace(headers={}))
    result = server.restore_step(0, token, request)
    with pytest.raises(HTTPException):
        server.restore_step(0, token, request)
    if failure == "none":
        assert result["token"]
        second = server.restore_step(0, result["token"], request)
        assert (
            not second["token"] and second["row"]["actual"] == 0 and writes == [46, 47]
        )
    else:
        assert not result["token"] and result["row"]["state"] != "confirmed"
        assert writes == ([46] if failure == "timeout" else [])


def test_restore_history_expires_after_abandoned_step(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "gateway", lambda _: ({}, "net"))
    with server.database() as db:
        for action in ["restore/hidden", "restore-running"]:
            db.execute(
                "INSERT INTO transactions(net,created,action,result) VALUES('net',datetime('now','-6 minutes'),?,?)",
                (action, json.dumps([{"state": "confirmed"}, {"state": "preview"}])),
            )
    results = server.history(0)
    assert [r["action"] for r in results] == ["unconfirmed", "interrupted"]
    assert all(
        r["rows"][0]["state"] == "confirmed" and r["rows"][1]["state"] == r["action"]
        for r in results
    )
