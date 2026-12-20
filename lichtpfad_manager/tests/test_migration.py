import json
import os
import zlib
from pathlib import Path

import pytest
from fastapi import HTTPException

import gateway_config
import lpcfg
import recovery
import server
import steinel


@pytest.mark.skipif(not os.getenv("LICHTPFAD_REFERENCE"), reason="private reference")
def test_rehearsal_offline_reservation_and_integrity(monkeypatch, tmp_path):
    raw = Path(os.environ["LICHTPFAD_REFERENCE"]).read_bytes()
    network = steinel.parse(raw)["meshUUID"]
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

    assert probe(sender)["bytes"] > 0
    assert not list(tmp_path.iterdir())
    with pytest.raises(HTTPException):
        probe(int(steinel.parse(raw)["nodes"][0]["unicastAddress"], 16))
    gateway_config.sender_path(tmp_path, network, sender).touch()
    with pytest.raises(HTTPException) as error:
        probe(sender)
    assert error.value.status_code == 409
