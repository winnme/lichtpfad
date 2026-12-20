import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

import server
import vendor_codec as codec
import vendor_simulation as sim

BASE = "/api/simulation/vendor/"
PROPOSAL = {"field": 5, "before": 0, "target": 1}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def demo():
    return sim.Simulator()


@pytest.mark.anyio
async def test_ingress_without_gateway_restricted_preview_and_restore(
    tmp_path, monkeypatch, demo
):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "vendor_demo", demo)
    for name in ("fetch", "gateway", "gateways", "lc_job"):
        monkeypatch.setattr(
            server, name, lambda *_: pytest.fail("unexpected gateway access")
        )
    roles = [{"user_id": u, "role": r} for u, r in [("A", "admin"), ("B", "operator")]]
    (tmp_path / "options.json").write_text(json.dumps({"roles": roles, "gateways": []}))
    transport = httpx.ASGITransport(app=server.app, client=("172.30.32.2", 443))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        operator = {"x-remote-user-id": "B", "x-steinel": "1"}
        admin = operator | {"x-remote-user-id": "A"}
        viewer = operator | {"x-remote-user-id": "C"}
        catalog = (await c.get(BASE + "catalog")).json()
        assert catalog["simulation"] and catalog["fields"] == codec.catalog()

        async def post(action, body, headers=operator, status=200):
            response = await c.post(BASE + action, json=body, headers=headers)
            assert response.status_code == status
            if status == 200:
                assert response.json()["simulation"] is True
                return response.json()

        for headers in (viewer, {"x-remote-user-id": "A"}):
            await post("preview", PROPOSAL, headers, 403)
        for changes in (
            {"field": 7},
            {"field": 22},
            {"field": 0},
            {"field": 41, "before": [], "target": [1, 1]},
            {"field": 41, "before": [], "target": [True]},
            {"field": 41, "before": [0], "target": [1]},
            {"field": 41, "before": [], "target": [1, 2, 3, 4, 5, 6]},
            {"field": 41, "before": 0, "target": [1]},
            {"target": []},
            {"target": True},
            {"target": "1"},
            {"target": 2},
            {"target": 0},
            {"before": -1},
            {"address": 1},
            {"raw": "01"},
            {"gateway": 0},
            {"drop_reply": 1},
        ):
            await post("preview", PROPOSAL | changes, status=422)
        plan = await post("preview", PROPOSAL)
        assert plan["set"] == codec.set_pdu(5, 1).hex()
        assert plan["get"] == codec.get_pdu(5).hex()
        ref = {"session": plan["session"]}
        approve = ref | {"token": plan["token"]}
        await post("restore", ref, status=409)
        await post("confirm", approve, admin, 409)
        await post("confirm", approve, viewer, 403)
        await post("confirm", approve | {"target": 0}, status=422)
        result = await post("confirm", approve)
        assert result["verified"] and result["actual"] == 1 and not result["restore"]
        await post("confirm", approve, status=409)
        await post("restore", ref, admin, 409)
        await post("restore", ref | {"target": 123}, status=422)
        undo = await post("restore", ref)
        assert undo["restore"] and undo["before"] == 1 and undo["target"] == 0
        newer = await post("restore", ref)
        await post("confirm", ref | {"token": undo["token"]}, status=409)
        req = ref | {"token": newer["token"]}
        restored = await post("confirm", req)
        assert restored["verified"] and restored["actual"] == 0 and restored["restore"]
        await post("confirm", req, status=409)
        assert not demo.sessions
        with server.database() as db:
            rows = json.dumps(db.execute("SELECT * FROM audit").fetchall())
            assert plan["token"] not in rows and plan["session"] not in rows


def test_preview_expiry_and_read_drift_block_writes(demo):
    plan = demo.preview("A", 11, 0, 65535, False)
    state = demo.sessions[plan["session"]]
    state.deadline = 0
    with pytest.raises(sim.Conflict):
        demo.step("A", plan["session"], plan["token"])
    assert state.lamp.value == 0
    plan = demo.preview("A", 11, 0, 65535, False)
    state = demo.sessions[plan["session"]]
    state.lamp.value = 65535
    with pytest.raises(sim.Conflict):
        demo.step("A", plan["session"], plan["token"])
    assert state.token == "" and not state.attempted


def test_restore_bound_to_verified_current_value_and_session(demo):
    plan = demo.preview("A", 11, 0, 65535, True)
    key = plan["session"]
    state = demo.sessions[key]
    result = demo.step("A", key, plan["token"])
    assert result["actual"] is None and not result["verified"]
    state.lamp.value = 0
    with pytest.raises(sim.Conflict):
        demo.step("A", key)
    state.lamp.value = 65535
    undo = demo.step("A", key)
    state.lamp.value = 0
    with pytest.raises(sim.Conflict):
        demo.step("A", key, undo["token"])
    state.expires = 0
    with pytest.raises(sim.Conflict):
        demo.step("A", key)


@pytest.mark.parametrize("reply", [TimeoutError(), ValueError(), None, 0])
def test_bad_post_write_read_never_verifies_or_replays(demo, monkeypatch, reply):
    plan = demo.preview("A", 5, 0, 1, False)
    key = plan["session"]
    real = codec.decode_status

    def read(field, raw):
        if real(field, raw) == 0:
            return 0
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(codec, "decode_status", read)
    assert not demo.step("A", key, plan["token"])["verified"]
    with pytest.raises(sim.Conflict):
        demo.step("A", key, plan["token"])
    monkeypatch.setattr(codec, "decode_status", real)
    undo = demo.step("A", key)
    assert demo.step("A", key, undo["token"])["verified"]


def test_concurrent_confirmations_have_exactly_one_winner(demo):
    plan = demo.preview("A", 5, 0, 1, False)

    def submit(_):
        try:
            return demo.step("A", plan["session"], plan["token"])["verified"]
        except sim.Conflict:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(submit, range(4))) == 1


def test_every_supported_codec_rehearses_both_directions(demo):
    supported = [row for row in codec.catalog() if row["encodable"]]
    assert supported
    for row in supported:
        field, low, high = row["field"], row["minimum"], row["maximum"]
        if row["codec"] == "address_list":
            low, high = [], [low, high]
        plan = demo.preview("A", field, low, high, False)
        key = plan["session"]
        changed = demo.step("A", key, plan["token"])
        assert changed["verified"] and changed["actual"] == high, row["name"]
        undo = demo.step("A", key)
        restored = demo.step("A", key, undo["token"])
        assert restored["verified"] and restored["actual"] == low, row["name"]
    assert not demo.sessions


def test_interrupted_restore_is_verified_without_repeating_write(demo, monkeypatch):
    plan = demo.preview("A", 5, 0, 1, False)
    key = plan["session"]
    demo.step("A", key, plan["token"])
    undo = demo.step("A", key)
    lamp = demo.sessions[key].lamp
    real = lamp.exchange
    writes = []

    def interrupt(packet):
        if packet == codec.set_pdu(5, 0):
            writes.append(packet)
        if lamp.value == 0:
            raise TimeoutError
        return real(packet)

    monkeypatch.setattr(lamp, "exchange", interrupt)
    assert not demo.step("A", key, undo["token"])["verified"]
    with pytest.raises(sim.Conflict):
        demo.step("A", key)
    monkeypatch.setattr(lamp, "exchange", real)
    result = demo.step("A", key)
    assert result["verified"] and result["restore"] and result["actual"] == 0
    assert len(writes) == 1 and not demo.sessions


def test_address_list_approval_preserves_order_and_immutable_baseline(demo):
    old = [1, 4660]
    new = [4660, 1, 32767]
    plan = demo.preview("A", 41, old, new, False)
    old.clear()
    new.clear()
    plan["target"].clear()
    plan["before"].clear()
    key = plan["session"]
    assert demo.step("A", key, plan["token"])["actual"] == [4660, 1, 32767]
    undo = demo.step("A", key)
    assert undo["target"] == [1, 4660]
    assert demo.step("A", key, undo["token"])["actual"] == [1, 4660]
