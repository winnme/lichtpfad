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


def result(seq, payload=None, success=True):
    return {"id": seq, "type": "result", "success": success, "result": payload}


ADD = {"id": 3, "type": "event", "event": {"add": [RECORD]}}
REMOVE = {"id": 3, "type": "event", "event": {"remove": [RECORD]}}
GRANT = result(5, {"response": {"host": IP, "credential": "a" * 64}})


class Socket:
    def __init__(self, *messages, devices=(DEVICE,)):
        self.frames = iter(
            [
                {"type": "auth_required"},
                {"type": "auth_ok"},
                result(1, devices),
                result(
                    2, [{"entry_id": "parent", "domain": "esphome", "state": "loaded"}]
                ),
                *messages,
            ]
        )
        self.requests = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def send(self, message):
        self.last = json.loads(message)
        self.requests.append(self.last["type"])

    def recv(self, timeout):
        assert 0 < timeout <= 15
        frame = next(self.frames)
        if frame is None:
            raise TimeoutError
        return json.dumps(frame)


def sockets(monkeypatch, *items):
    connections = iter(items)
    monkeypatch.setattr(discovery, "connect", lambda *a, **kw: next(connections))


@pytest.mark.parametrize(
    "messages,expected",
    [
        ([ADD, result(3), None, result(4), GRANT], True),
        ([result(3), None, ADD, result(4), GRANT], True),
        ([result(3), ADD, None, REMOVE, result(4)], False),
        ([result(3), ADD | {"id": 4}, None, result(4)], False),
        ([result(3), None, result(8), ADD, result(4), REMOVE, result(6), GRANT], True),
    ],
)
def test_subscription_retains_only_own_events_until_ack(
    monkeypatch, messages, expected
):
    ws = Socket(*messages)
    sockets(monkeypatch, ws)
    assert bool(discovery.discover("test")) is expected
    assert ws.requests.count("call_service") == int(expected)


@pytest.mark.parametrize(
    "last,error", [(None, TimeoutError), (result(4, success=False), ValueError)]
)
def test_missing_unsubscribe_ack_blocks_delegation(monkeypatch, last, error):
    ws = Socket(result(3), ADD, None, result(9), last)
    sockets(monkeypatch, ws)
    with pytest.raises(error):
        discovery.discover("test", {MAC})
    assert "call_service" not in ws.requests


@pytest.mark.parametrize("devices,found", [([DEVICE], True), ([], False)])
def test_bound_missing_gets_one_fresh_ownership_check(monkeypatch, devices, found):
    first = Socket(result(3), None, result(4))
    second = Socket(result(3), ADD, None, result(4), GRANT, devices=devices)
    sockets(monkeypatch, first, second)
    assert bool(discovery.discover("test", {MAC})) is found
    assert second.requests.count("call_service") == int(found)


def test_absent_gateway_has_only_one_additional_window(monkeypatch):
    first, second = [Socket(result(3), None, result(4)) for _ in range(2)]
    sockets(monkeypatch, first, second)
    assert discovery.discover("test", {MAC}) == {}
    assert second.last["type"] == "unsubscribe_events"


@pytest.mark.parametrize(
    "host,key",
    [(IP, "a" * 64), ("192.168.10.3", "b" * 64), (IP, ""), ("127.0.0.1", "c" * 64)],
)
def test_discover_only_encrypted_action_matching_address(monkeypatch, host, key):
    ws = Socket(
        result(3),
        ADD,
        None,
        result(4),
        result(5, {"response": {"host": host, "credential": key}}),
    )
    sockets(monkeypatch, ws)
    found = discovery.discover("test", {MAC})
    assert ws.requests.count("call_service") == 1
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


@pytest.mark.parametrize(
    "reply",
    [
        result(5),
        result(5, success=False),
        result(5, {"response": {"host": IP, "credential": ""}}),
    ],
)
def test_empty_or_revoked_credential_never_retried(monkeypatch, reply):
    ws = Socket(result(3), ADD, None, result(4), reply)
    sockets(monkeypatch, ws)
    assert discovery.discover("test", {MAC}) == {}
    assert ws.requests.count("call_service") == 1


def test_failed_retry_preserves_first_grant_and_denial(monkeypatch):
    denied, missing = "112233445566", "001122334455"
    device = DEVICE | {"connections": [("mac", mac) for mac in (MAC, denied, missing)]}
    other = RECORD | {
        "name": "other." + discovery.SERVICE,
        "properties": RECORD["properties"] | {"mac": denied},
    }
    both = ADD | {"event": {"add": [RECORD, other]}}
    first = Socket(result(3), both, None, result(4), GRANT, result(6), devices=[device])
    second = Socket(result(3), both, None, None, devices=[device])
    sockets(monkeypatch, first, second)
    found = discovery.discover("test", {MAC, denied, missing})
    assert list(found) == [MAC]
    assert first.requests.count("call_service") == 2
    assert "call_service" not in second.requests


def test_incomplete_exchange_clears_previous_delegation(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "manual_gateways", list)
    with server.database() as db:
        initial = discovery.merge(db, [], {MAC: {"host": IP, "password": "d" * 64}})
    monkeypatch.setattr(server, "managed", initial)
    sockets(monkeypatch, Socket(result(3), ADD, None, None))

    class Stop:
        done = False

        def is_set(self):
            return self.done

        def wait(self, seconds):
            self.done = True
            assert seconds == 45

    server.watch_gateways(Stop(), "test")
    assert server.managed[0]["host"] == ""
    assert "password" not in server.managed[0]
