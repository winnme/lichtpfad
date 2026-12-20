import json
import os
import struct
import subprocess
from pathlib import Path

import pytest

import editor
import lpcfg
import portable
import simulator
import steinel

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def runner(tmp_path_factory):
    target = tmp_path_factory.mktemp("simulator") / "sim"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fsanitize=address,undefined",
            "-I",
            ROOT / "tests/lpcfg",
            "-I",
            ROOT / "esphome/components/steinel_mesh",
            ROOT / "tests/lpcfg/simulator.cpp",
            "-o",
            target,
        ],
        check=True,
    )
    return target


@pytest.fixture(scope="module")
def sample():
    return subprocess.check_output(
        ["node", ROOT / "lichtpfad_manager/tests/example.mjs"]
    )


def edit(raw):
    model = editor.model(raw, 1)
    fields = model.pop("fields")
    model["changes"] = [
        {"index": i, "before": f["value"], "after": 180}
        for i, f in enumerate(fields)
        if f["field"] == "seconds" and f["targets"] == [2]
    ]
    return editor.apply(raw, 1, model)


def test_activation_reboot_and_restore(sample, runner, monkeypatch):
    monkeypatch.setattr(simulator, "RUNNER", runner)
    secret = os.urandom(24)
    draft = lpcfg.encode(edit(sample), secret, 2, lpcfg.preserve_original(sample, []))
    monkeypatch.delenv("LICHTPFAD_SIMULATOR", raising=False)
    assert not portable.convert("preview", secret, draft, None)["canRehearse"]
    monkeypatch.setenv("LICHTPFAD_SIMULATOR", "1")
    assert portable.convert("preview", secret, draft, None)["canRehearse"]
    report = simulator.rehearse(draft, secret)
    assert [r["confirmed"] for r in report["products"]] == [["seconds"], []]
    assert report["revision"] == "2" and report["restored"] == "3"
    assert [r["active"]["seconds"] for r in report["products"]] == [180, 120]
    assert [r["before"]["seconds"] for r in report["products"]] == [120, 120]
    assert all(r["active"]["leader"] == 5 for r in report["products"])
    assert "uuid" not in json.dumps(report).lower()
    with pytest.raises(ValueError):
        simulator.rehearse(draft, os.urandom(24))
    with pytest.raises(ValueError):
        simulator.rehearse(draft[:-1], secret)
    with pytest.raises(ValueError):
        simulator.rehearse(lpcfg.encode(sample, secret), secret)


def test_runtime_projection_profile_ownership_and_conflicts(sample):
    data = steinel.parse(sample)
    v = data["steinel"]
    v["lightingSettings"][0]["mainLightTime"] = 240

    def resolve():
        return simulator.resolve(json.dumps(data).encode())

    assert resolve()[2][1][10] == 120
    v["addressProfiles"].pop(1)
    row = resolve()[2][1]
    assert row[3] == 49152 and row[10] == 240
    v["addressProfiles"].append({"address": 2, "profileId": "p6"})
    v["addressProfiles"].append({"address": 2, "profileId": "p2"})
    with pytest.raises(ValueError):
        resolve()
    v["addressProfiles"].pop()
    v["lightingSettings"][2]["mainLightTime"] = True
    with pytest.raises(ValueError):
        resolve()


def test_cpp_activation_rejects_mismatched_runtime_and_invalid_records(sample, runner):
    secret = os.urandom(24)
    base = simulator.resolve(sample)
    start = simulator.image(lpcfg.encode(sample, secret), base)
    draft = lpcfg.encode(edit(sample), secret, 2)
    image = simulator.image(draft, simulator.resolve(edit(sample)))
    end = simulator.image(lpcfg.encode(sample, secret, 3), base)

    def run(middle):
        return subprocess.run(
            [runner],
            check=False,
            input=start + middle + end,
            capture_output=True,
            timeout=10,
        )

    assert run(image).returncode == 0
    offset = 8 + len(draft)
    for position, value in [
        (0, 0),
        (4, image[offset + 4] ^ 1),
        (20, 1),
        (28, 17),
        (29, image[offset + 29] ^ 1),
        (29 + 24, 127),
        (29 + 26, 127),
        (29 + 40, 0),
        (29 + 41, 0),
        (29 + 29, 101),
        (29 + 31, 2),
    ]:
        bad = bytearray(image)
        bad[offset + position] = value
        result = run(bad)
        assert result.returncode == 1 and not result.stdout and not result.stderr
    # Change both revision headers to check the monotonicity check against
    # the active slot, independently of the archive/plan header comparison.
    stale = bytearray(image)
    for position in (4 + 24, offset + 20):
        struct.pack_into("<Q", stale, position, 1)
    assert run(stale).returncode == 1
    assert run(image[:-1]).returncode == 1


def test_stage_profiles_commit_and_native_readback(sample, tmp_path):
    from uuid import UUID

    import httpx
    from fastapi import HTTPException

    import gateway_config as gw

    secret = os.urandom(24)
    raw = (
        Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
        if os.getenv("LICHTPFAD_REFERENCE")
        else sample
    )
    data = steinel.parse(raw)
    baseline = lpcfg.encode(raw, secret)
    app = data["appKeys"][0]
    net = UUID(data["meshUUID"])
    info = {
        "profileFormat": 1,
        "network": net.hex,
        "phase": 0,
        "device": "001122334455",
        "challenge": os.urandom(16).hex(),
        "appIndex": app["index"],
        "bytes": len(baseline),
        "revision": 1,
        "capacity": 32768,
    }
    requests = []
    saved = {}

    def respond(req):
        action = req.url.path.split("/")[-1]
        requests.append(action)
        if action == "export":
            return httpx.Response(
                200, content=baseline if info["revision"] == 1 else saved["import"]
            )
        if action == "import":
            saved[action] = req.content
        if action == "validate":
            info.update(phase=3, pending=2)
        if action == "areas":
            saved[action] = req.content
            return httpx.Response(200, json={"pending": 2, "profiles": acknowledged})
        if action == "discard":
            info.update(phase=0)
        if action == "commit":
            info.update(phase=0, revision=2, bytes=len(saved["import"]))
        return httpx.Response(200, json=info)

    with httpx.Client(
        transport=httpx.MockTransport(respond), base_url="http://test"
    ) as client:
        del info["profileFormat"]
        with pytest.raises(HTTPException) as exc:
            gw.stage(client, tmp_path, "example", edit(raw), secret, profiles=True)
        assert exc.value.status_code == 409 and requests == ["info"]
        info["profileFormat"] = 1
        changed = steinel.parse(raw)
        changed["nodes"][0]["deviceKey"] = os.urandom(16).hex()
        with pytest.raises(ValueError):
            gw.stage(
                client,
                tmp_path,
                "example",
                json.dumps(changed).encode(),
                secret,
                profiles=True,
            )
        assert "import" not in requests
        acknowledged = 1
        with pytest.raises(ValueError):
            gw.stage(client, tmp_path, "example", edit(raw), secret, profiles=True)
        assert requests[-2:] == ["areas", "discard"] and info["phase"] == 0
        requests.clear()
        acknowledged = 2
        preview = gw.stage(
            client, tmp_path, "example", edit(raw), secret, profiles=True
        )
        assert sorted((t["address"], t["seconds"]) for t in preview["targets"]) == [
            (2, 180),
            (6, 120),
        ]
        assert requests == ["info", "export", "import", "validate", "areas"]
        result = gw.finish(client, "example", "commit", preview["token"].encode())
        assert result["verified"] and result["restartRequired"]
        assert requests[-2:] == ["commit", "export"]
    if not os.getenv("LICHTPFAD_PSA_ROOT"):
        return
    psa = Path(os.environ["LICHTPFAD_PSA_ROOT"])
    component = ROOT / "esphome/components/steinel_mesh"
    source = (component / "steinel_config.cpp").read_text()
    code = source[source.index("using Digest =") : source.index("bool read_digest(")]
    code += source[source.index("bool mac(") : source.index("// All calls run")]
    code += source[source.index("using Sealed =") : source.index("}  // namespace\n")]
    generated = (
        (ROOT / "tests/lpcfg/profiles.cpp")
        .read_text()
        .replace("// PRODUCTION_AREA_CODE", code)
    )
    executable = tmp_path / "profiles"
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
            ROOT / "tests/lpcfg",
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
        input=generated.encode(),
        check=True,
    )
    nodes = {steinel.address(n["unicastAddress"]): n for n in data["nodes"]}
    ids = b"".join(UUID(nodes[a]["UUID"]).bytes for a in (2, 6))
    old_map = gw.seal_areas(gw.area_plan(data)[0], info, baseline, app)
    payload = (
        net.bytes
        + bytes.fromhex(app["key"])
        + ids
        + b"".join(
            simulator.frame(b)
            for b in (baseline, saved["import"], saved["areas"], old_map)
        )
    )
    subprocess.run([executable], input=payload, check=True)


@pytest.mark.skipif(not os.getenv("LICHTPFAD_PSA_ROOT"), reason="requires PSA Crypto")
def test_pairing_native_handlers_reject_wrong_key_and_restore_exact_archive(
    tmp_path, sample
):
    from uuid import UUID

    import httpx

    import gateway_config as gw

    psa = Path(os.environ["LICHTPFAD_PSA_ROOT"])
    component = ROOT / "esphome/components/steinel_mesh"
    source = (component / "steinel_config.cpp").read_text()
    generated = (
        (ROOT / "tests/lpcfg/paired.cpp")
        .read_text()
        .replace(
            "// PRODUCTION_HANDLERS",
            source[source.index("namespace esphome::steinel_mesh {") :],
        )
    )
    binary = tmp_path / "paired"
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
            ROOT / "tests/lpcfg",
            "-I",
            component,
            "-x",
            "c++",
            "-",
            "-x",
            "none",
            lib,
            "-o",
            binary,
        ],
        input=generated.encode(),
        check=True,
    )
    raw = (
        Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
        if os.getenv("LICHTPFAD_REFERENCE")
        else sample
    )
    network = UUID(steinel.parse(raw)["meshUUID"]).bytes
    record = b"LPP1" + bytes(range(6)) + network + os.urandom(16)
    password = os.urandom(24)

    with subprocess.Popen(
        [binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as process:
        process.stdin.write(record)

        def handle(req):
            if req.url.path.endswith("/restart") and req.headers.get("X-LP-Proof"):
                wrong = httpx.Request(
                    "POST", req.url, headers={"X-LP-Proof": "00" * 32}
                )
                assert send(wrong).status_code == 409
            return send(req)

        def send(req):
            fields = [
                req.url.path.split("/")[-1],
                req.headers.get("X-LP-SHA256", ""),
                req.headers.get("X-LP-Proof", ""),
                str(len(req.content)),
                "",
            ]
            process.stdin.write("\n".join(fields).encode() + req.content)
            process.stdin.flush()
            code, length = map(int, process.stdout.readline().split())
            return httpx.Response(code, content=process.stdout.read(length))

        with httpx.Client(
            transport=httpx.MockTransport(handle), base_url="http://test"
        ) as client:
            info = gw.request(client, "status")
            assert (
                info["pairing"] == 1
                and info["archiveOnly"]
                and not info["meshActivation"]
            )
            for action in ["changes", "areas", "restart"]:
                with pytest.raises(httpx.HTTPStatusError):
                    gw.request(client, action)
            with pytest.raises(httpx.HTTPStatusError):
                gw.stage(
                    client,
                    tmp_path,
                    "empty",
                    raw,
                    password,
                    pairing=(record[:26] + os.urandom(16)).hex(),
                )
            assert gw.request(client, "status")["bytes"] == 0
            for verb in ["discard", "commit"]:
                staged = gw.stage(
                    client, tmp_path, "empty", raw, password, pairing=record.hex()
                )
                assert staged["archiveOnly"] and staged["revision"] == 1
                assert gw.request(client, "status")["phase"] == 3
                result = gw.finish(client, "empty", verb, staged["token"].encode())
                assert result["verified"] == (verb == "commit")
            assert lpcfg.decode(gw.export(client), password) == (raw, 1, [])
            assert gw.request(client, "status")["archiveOnly"]
            assert gw.request(client, "boot") == 0
            if os.getenv("LICHTPFAD_REFERENCE"):
                assert info["bootstrapFormat"] == 1
                for sender in (0, 2, 5, 0x8000):
                    with pytest.raises(ValueError):
                        gw.stage(
                            client,
                            tmp_path,
                            "empty",
                            raw,
                            password,
                            pairing=record.hex(),
                            sender=sender,
                        )
                for verb in ("discard", "commit"):
                    staged = gw.stage(
                        client,
                        tmp_path,
                        "empty",
                        raw,
                        password,
                        pairing=record.hex(),
                        sender=0x1901,
                    )
                    assert (
                        staged["sender"] == 0x1901 and gw.request(client, "boot") == 0
                    )
                    assert staged["setupRestart"]
                    proof = gw.STAGED["empty"][4]["restart"]
                    with pytest.raises(httpx.HTTPStatusError):
                        gw.request(client, "restart", b"", {"X-LP-Proof": proof})
                    result = gw.finish(client, "empty", verb, staged["token"].encode())
                    assert result["restarting"] == (verb == "commit")
                    assert not result["restartRequired"]
                    with pytest.raises(httpx.HTTPStatusError):
                        gw.request(client, "restart", b"", {"X-LP-Proof": proof})
                    assert gw.request(client, "boot") == (
                        0x1901 if verb == "commit" else 0
                    )
                assert lpcfg.decode(gw.export(client), password)[0] == raw
                with pytest.raises(gw.HTTPException) as exc:
                    gw.stage(
                        client,
                        tmp_path,
                        "second",
                        raw,
                        password,
                        pairing=record.hex(),
                        sender=0x1901,
                    )
                assert exc.value.status_code == 409
        process.stdin.close()
        assert process.wait(timeout=5) == 0


def test_setup_restart_lost_reply_keeps_verified_commit(tmp_path, monkeypatch):
    import hashlib
    import time

    import httpx

    import gateway_config as gw

    blob = b"verified readback"
    digest = hashlib.sha256(blob).hexdigest()
    reservation = tmp_path / "sender"
    calls = []

    def request(client, verb, *args):
        calls.append(verb)
        if verb == "restart":
            raise httpx.ReadTimeout("gateway rebooted")
        return {"revision": 1, "phase": 0, "bytes": len(blob)}

    monkeypatch.setattr(gw, "request", request)
    monkeypatch.setattr(gw, "export", lambda _: blob)
    gw.STAGED["restart-test"] = (
        "preview",
        time.monotonic() + 60,
        1,
        digest,
        {"commit": "commit-proof", "restart": "restart-proof"},
        1,
        reservation,
    )
    result = gw.finish(None, "restart-test", "commit", b"preview")
    assert result["verified"] and result["restartRequired"] and not result["restarting"]
    assert reservation.exists() and "restart-test" not in gw.STAGED
    assert calls == ["commit", "restart"]
