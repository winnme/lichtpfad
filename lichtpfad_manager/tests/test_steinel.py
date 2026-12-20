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
