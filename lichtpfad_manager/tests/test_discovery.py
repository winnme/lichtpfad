import json
import sqlite3

import pytest

import discovery
import server

MAC = "aabbccddeeff"
IP = "192.168.10.2"
DEVICE = {
    "config_entries": ["parent"],
    "connections": [["mac", "aa:bb:cc:dd:ee:ff"]],
}
RECORD = {
    "type": discovery.SERVICE,
    "name": "lichtpfad-gateway." + discovery.SERVICE,
    "properties": {
        "mac": MAC,
        "api_encryption": "Noise_test",
        "project_name": "winnme.lichtpfad",
    },
    "ip_addresses": [IP],
}


@pytest.mark.parametrize(
    "device,changed",
    [
        ({}, {}),
        (DEVICE | {"config_entries": ["unrelated"]}, {}),
        (DEVICE, {"api_encryption": ""}),
        (DEVICE, {"project_name": "other"}),
        (DEVICE, {"mac": "112233445566"}),
        (DEVICE | {"disabled_by": "user"}, {}),
    ],
)
def test_candidates_untrusted_or_unpaired_ignored(device, changed):
    row = RECORD | {"properties": RECORD["properties"] | changed}
    assert not list(discovery.candidates([device], [row], {"parent"}))


@pytest.mark.parametrize(
    "host,key",
    [(IP, "a" * 64), ("192.168.10.3", "b" * 64), (IP, ""), ("127.0.0.1", "c" * 64)],
)
def test_discover_only_encrypted_action_matching_address(monkeypatch, host, key):
    class Socket:
        def __enter__(self):
            self.frames = iter(
                [
                    {"type": "auth_required"},
                    {"type": "auth_ok"},
                    {"result": [DEVICE]},
                    {
                        "result": [
                            {
                                "entry_id": "parent",
                                "domain": "esphome",
                                "state": "loaded",
                            }
                        ]
                    },
                    {"success": True},
                    {"event": {"add": [RECORD]}},
                    None,
                    {"id": 4},
                    {
                        "id": 5,
                        "success": True,
                        "result": {"response": {"host": host, "credential": key}},
                    },
                ]
            )
            return self

        def __exit__(self, *args):
            pass

        def send(self, message):
            self.last = json.loads(message)

        def recv(self, timeout):
            frame = next(self.frames)
            if frame is None:
                raise TimeoutError
            return json.dumps(frame)

    ws = Socket()
    monkeypatch.setattr(discovery, "connect", lambda *a, **kw: ws)
    found = discovery.discover("test")
    assert ws.last["service"] == "lichtpfad_gateway_lichtpfad_authorize"
    assert ws.last["service_data"] == {"station": MAC}
    assert bool(found) == bool(host == IP and key)


def test_merge_manual_and_auto_survive_restart_offline_and_ip_change(
    tmp_path, monkeypatch
):
    path = tmp_path / "test.sqlite"
    manual = [{"project": "Home", "network": "LAN", "host": IP, "journal": True}]
    item = {"host": IP, "username": "lp-manager", "password": "d" * 64}
    second = "112233445566"
    with sqlite3.connect(path) as db:
        initial = discovery.merge(
            db, manual, {MAC: item, second: item | {"host": "192.168.10.3"}}
        )
        assert len(initial) == 2 and initial[0]["journal"]
        assert initial[0]["net"] == json.dumps(["Home", "LAN", IP])
    db.close()
    with sqlite3.connect(path) as db:
        later = discovery.merge(db, manual, {MAC: item | {"host": "192.168.10.4"}})
        assert [x["net"] for x in initial] == [x["net"] for x in later]
        monkeypatch.setattr(server, "managed", later)
        assert server.gateway(0)[0]["host"] == "192.168.10.4"
        with pytest.raises(server.HTTPException) as exc:
            server.gateway(1)
        assert exc.value.status_code == 503
        assert item["password"] not in json.dumps(server.projects())
        assert item["password"] not in "".join(db.iterdump())
    db.close()


def test_candidates_cached_initial_advertisement_still_checks_firmware():
    txt = RECORD["properties"] | {"api_encryption_supported": "Noise_test"}
    del txt["api_encryption"]
    assert list(
        discovery.candidates([DEVICE], [RECORD | {"properties": txt}], {"parent"})
    ) == [(MAC, "lichtpfad_gateway_lichtpfad_authorize", [IP])]


def test_access_service_survives_revocation_without_storing_credentials():
    service = "gateway_lichtpfad_access"
    with sqlite3.connect(":memory:") as db:
        discovery.merge(
            db, [], {MAC: {"host": IP, "password": "d" * 64, "service": service}}
        )
        offline = discovery.merge(db, [], {})[0]
        assert offline["service"] == service and not offline["host"]
        assert "d" * 64 not in "".join(db.iterdump())
    db.close()
    with pytest.raises(ValueError):
        discovery.access("test", "unrelated", True)
