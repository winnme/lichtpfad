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
