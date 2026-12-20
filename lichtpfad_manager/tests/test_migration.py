import json
import os
import subprocess
import zlib
from pathlib import Path

import pytest
from fastapi import HTTPException

import gateway_config
import lpcfg
import recovery
import server
import steinel


@pytest.fixture(
    params=[
        "synthetic",
        pytest.param(
            "private",
            marks=pytest.mark.skipif(
                not os.getenv("LICHTPFAD_REFERENCE"), reason="private reference"
            ),
        ),
    ]
)
def migration_export(request):
    if request.param == "private":
        return Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
    sample = json.loads(
        subprocess.check_output(["node", Path(__file__).with_name("example.mjs")])
    )
    sample["provisioners"] = [
        {"allocatedUnicastRange": [{"lowAddress": "0001", "highAddress": "1FFF"}]}
    ]
    return json.dumps(sample).encode()


def test_rehearsal_offline_reservation_and_integrity(
    monkeypatch, tmp_path, migration_export
):
    raw = migration_export
    data = steinel.parse(raw)
    network = data["meshUUID"]
    password = os.urandom(24)
    value = "aa" * 27
    rows = [[80, value, zlib.crc32(value.encode())]]
    record = {
        "archive": lpcfg.encode(raw, password, 4).hex(),
        "revision": 4,
        "device": "01" * 6,
        "network": server.UUID(network).hex,
        "configuration": {"profiles": [], "neighbors": []},
        "editor": {
            "version": 1,
            "records": rows,
            "crc": zlib.crc32(json.dumps(rows, separators=(",", ":")).encode()),
        },
    }
    bundle = recovery.seal(record, password)
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "gateway", lambda _: pytest.fail("Gateway access"))
    sender = 0x1901

    def probe(address):
        return server.recover(
            0, "rehearse", password, address.to_bytes(2, "little") + bundle
        )

    report = probe(sender)
    assert report["sender"] == sender and report["bytes"] > 0
    assert report["nodes"] == len(data["nodes"])
    assert report["elements"] == sum(len(n["elements"]) for n in data["nodes"])
    assert not list(tmp_path.iterdir())
    with pytest.raises(HTTPException):
        probe(int(data["nodes"][0]["unicastAddress"], 16))
    gateway_config.sender_path(tmp_path, network, sender).touch()
    with pytest.raises(HTTPException) as error:
        probe(sender)
    assert error.value.status_code == 409
