"""Offline vectors. No discovery, connection or write to a physical device."""

import hashlib
import io
import json
import os
import zipfile
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

import bluez_probe
import dfu
import server


def test_advertisement_distinguishes_modes_and_missing_revisions():
    normal = dfu.advertisement("Spot ONE SC", bytes.fromhex("571b01090007043412"))
    assert normal == {
        "mode": "application",
        "firmware": "1.9.0",
        "bootloader": 7,
        "hardware": 4,
        "hash_id": 4660,
    }
    boot = dfu.advertisement("SfuTg", bytes.fromhex("571b07341204"))
    assert boot == normal | {"mode": "SfuTg", "firmware": None}
    assert dfu.advertisement("", bytes.fromhex("571b0109000700"))["hardware"] is None
    assert dfu.advertisement("", bytes.fromhex("571b010900"))["bootloader"] is None
    assert dfu.advertisement("SfuTg", bytes.fromhex("571b073412"))["hardware"] is None
    for raw in (b"", b"\x57", b"\x57\x1b", bytes.fromhex("581b0109000704")):
        assert dfu.advertisement("", raw) is None


def test_cached_devices_require_same_adapter_service_and_flags():
    def props(**values):
        return {key: SimpleNamespace(value=v) for key, v in values.items()}

    adapter = "/org/bluez/hci1"
    path = adapter + "/dev_AA"
    service = path + "/service0001"
    objects = {
        path: {
            "org.bluez.Device1": props(
                ManufacturerData={
                    1379: SimpleNamespace(value=bytes.fromhex("571b07341204"))
                },
                Name="SfuTg",
                Address="00:11:22:33:44:55",
                ServicesResolved=True,
            )
        },
        service: {"org.bluez.GattService1": props(Device=path, UUID=dfu.SERVICE)},
        service + "/control": {
            "org.bluez.GattCharacteristic1": props(
                Service=service, UUID=dfu.CONTROL, Flags=["write", "notify"]
            )
        },
        service + "/packet": {
            "org.bluez.GattCharacteristic1": props(
                Service=service, UUID=dfu.PACKET, Flags=["write-without-response"]
            )
        },
    }
    assert not bluez_probe.bluez_lamps(objects, "/org/bluez/hci0")
    (result,) = bluez_probe.bluez_lamps(objects, adapter)
    assert result["suffix"] == "44:55" and result["gatt"] == "secure"
    objects[service + "/packet"]["org.bluez.GattCharacteristic1"]["Service"].value = (
        service + "2"
    )
    assert bluez_probe.bluez_lamps(objects, adapter)[0]["gatt"] == "unknown"
    for char, mode in ((dfu.BONDED, "bonded"), (dfu.UNBONDED, "buttonless")):
        assert dfu.gatt_profile([(dfu.SERVICE, {char: ["write", "indicate"]})]) == mode
    assert (
        dfu.gatt_profile([(dfu.EXPERIMENTAL, {dfu.EXPERIMENTAL: ["write", "notify"]})])
        == "experimental"
    )


def test_control_frames_and_object_boundaries():
    frames = []

    class Recorder(dfu.VirtualBootloader):
        def control(self, frame):
            frames.append(frame.hex())
            return super().control(frame)

    peer = Recorder(4)
    dfu.transfer(peer, b"abc", b"123456789")
    assert frames == [
        "020000",
        "0601",
        "010103000000",
        "03",
        "04",
        "0602",
        "010204000000",
        "03",
        "04",
        "010204000000",
        "03",
        "04",
        "010201000000",
        "03",
        "04",
    ]
    assert peer.committed[2] == b"123456789"
    assert peer.control(b"\x06\x02").hex() == "60060104000000090000002639f4cb"
    with pytest.raises(dfu.ProtocolError, match="Unknown object state"):
        dfu.transfer(peer, b"abc", b"123456789")


@pytest.mark.parametrize(
    "fault", ["crc", "offset", "disconnect", "nack", "opcode", "short", "lost"]
)
def test_failed_transfer_stops_before_execution(fault):
    class Fault(dfu.VirtualBootloader):
        def control(self, frame):
            response = super().control(frame)
            if frame != b"\x03" or self.kind != 2:
                return response
            if fault == "disconnect":
                raise ConnectionError
            if fault == "lost":
                return b""
            if fault == "short":
                return response[:-1]
            changed = bytearray(response)
            changed[{"crc": -1, "offset": 3, "nack": 2, "opcode": 1}[fault]] ^= 1
            return changed

    peer = Fault()
    with pytest.raises((dfu.ProtocolError, ConnectionError)):
        dfu.transfer(peer, b"init", bytes(4100))
    assert peer.executions == 1 and not peer.committed[2]


def synthetic(monkeypatch):
    image = bytes(251308)
    init = (
        bytes.fromhex(
            "128b010a450801124108945510341a02cb0120002800300038acab0f422408031220"
        )
        + hashlib.sha256(image).digest()[::-1]
        + bytes.fromhex("480052040800120010001a40")
        + bytes(64)
    )
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(
            "manifest.json",
            json.dumps(
                {
                    "manifest": {
                        "application": {"bin_file": "app.bin", "dat_file": "app.dat"}
                    }
                }
            ),
        )
        z.writestr("app.bin", image)
        z.writestr("app.dat", init)
    blob = archive.getvalue()
    monkeypatch.setattr(dfu, "SIZE", len(blob))
    monkeypatch.setattr(dfu, "SHA256", hashlib.sha256(blob).hexdigest())
    return blob


def test_init_rejects_mismatched_application(monkeypatch):
    init, image = dfu.package(synthetic(monkeypatch))
    with pytest.raises(ValueError):
        dfu.check_init(init, image[:-1] + b"1")
    with pytest.raises(ValueError):
        dfu.check_init(init[:-1], image)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_ingress_rehearsal(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "DATA", tmp_path)
    (tmp_path / "options.json").write_text(
        json.dumps(
            {
                "gateways": [
                    {"host": "192.168.10.2", "project": "Lab", "network": "Test"}
                ]
            }
        )
    )
    blob = (
        Path(os.environ["SFU"]).read_bytes()
        if os.environ.get("SFU")
        else synthetic(monkeypatch)
    )
    path = "/api/0/firmware/rehearse"
    transport = httpx.ASGITransport(app=server.app, client=("172.30.32.2", 1))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.post(path, content=blob)).status_code == 403
        client.headers["x-steinel"] = "1"
        assert (await client.post(path, content=blob)).status_code == 415
        client.headers["content-type"] = "application/octet-stream"
        with server.simulation_lock:
            assert (await client.post(path, content=blob)).status_code == 409
        for data, status in (
            (blob[:-1], 422),
            (blob + b"x", 413),
            (b"X" + blob[1:], 422),
        ):
            assert (await client.post(path, content=data)).status_code == status

        async def chunks():
            for i in range(0, len(blob), 257):
                yield blob[i : i + 257]

        response = await client.post(path, content=chunks())
        assert response.status_code == 200
        report = response.json()
        assert report["simulation"] and not report["install"]
        assert report["objects"] == 63 and report["packets"] == 12586
        replay = await client.post(
            path, content=blob, headers={"X-DFU-Simulation": "recovery"}
        )
        assert replay.status_code == 200
        retried = replay.json()
        assert retried["simulation"] and not retried["install"]
        assert retried["reconnections"] == 62 and retried["packets"] == 12648
        assert retried["objects"] == 63 and retried["crc32"] == report["crc32"]
        if os.environ.get("SFU"):
            assert report["crc32"] == "ed5d1ac6"
            print(report)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "mode", ["cached", "connected", "new", "changed", "timeout", "wrong"]
)
async def test_probe_limits_bluez_operations(mode):
    adapter = "/org/bluez/hci0"
    address = "11:22:33:44:55:66"
    path = adapter + "/dev_11_22_33_44_55_66"

    def variant(v):
        return SimpleNamespace(value=v)

    device = {
        "ManufacturerData": variant(
            {1379: variant(bytes.fromhex("571b01070007013412"))}
        ),
        "Adapter": variant(adapter),
        "Name": variant("Spot ONE SC"),
        "Address": variant(address),
        "ServicesResolved": variant(True),
        "Connected": variant(mode == "connected"),
    }
    objects = {
        adapter: {"org.bluez.Adapter1": {"Powered": variant(True)}},
        path: {"org.bluez.Device1": device},
    }
    if mode == "wrong":
        device["ManufacturerData"] = variant({})
    calls = []

    class Bus:
        async def call(self, request):
            calls.append(request.member)
            if request.member == "Connect":
                assert request.path == path
                if mode == "timeout":
                    raise TimeoutError
                device["Connected"] = variant(True)
                if mode == "changed":
                    device["ManufacturerData"] = variant(
                        {1379: variant(bytes.fromhex("571b01070007023412"))}
                    )
            return SimpleNamespace(
                message_type=bluez_probe.MessageType.METHOD_RETURN, body=[objects]
            )

    task = bluez_probe.inspect_device(Bus(), "hci0", address, mode != "cached")
    if mode in ("wrong", "changed", "timeout"):
        with pytest.raises(TimeoutError if mode == "timeout" else ValueError):
            await task
    else:
        assert (await task)["firmware"] == "1.7.0"
    expected = ["GetManagedObjects"]
    if mode in ("new", "changed", "timeout"):
        expected.append("Connect")
        if mode != "timeout":
            expected.append("GetManagedObjects")
        expected.append("Disconnect")
    assert calls == expected


@pytest.mark.parametrize("size", [256, 512, 1024, 2048, 4096, 8192])
def test_variable_object_sizes_preserve_every_byte(size, monkeypatch):
    blob = (
        Path(os.environ["SFU"]).read_bytes()
        if os.environ.get("SFU")
        else synthetic(monkeypatch)
    )
    init, image = dfu.package(blob)
    peer = dfu.VirtualBootloader(size)
    dfu.transfer(peer, init, image)
    assert peer.committed == {1: init, 2: image}
    assert peer.executions == 1 + (len(image) + size - 1) // size


def test_resume_after_uncommitted_packet_and_compare_bytes(monkeypatch):
    blob = (
        Path(os.environ["SFU"]).read_bytes()
        if os.environ.get("SFU")
        else synthetic(monkeypatch)
    )
    job = dfu.Rehearsal(blob)
    first = job.advance("next")
    paused = job.advance("interrupt")
    assert paused["received"] == first["received"] == 32768
    assert not job.peer.pending
    while not job.closed:
        result = job.advance("next")
    assert result["objects"] == 63 and result["packets"] == 12587
    assert result["state"] == "verified" and not result["install"]
    assert job.peer.committed[2] == job.image
    with pytest.raises(dfu.ProtocolError):
        job.advance("next")


def test_rehearsal_rejects_bad_prefix_token_replay_and_other_user(monkeypatch):
    blob = synthetic(monkeypatch)
    job = dfu.Rehearsal(blob)
    job.advance("next")
    job.peer.committed[2][0] ^= 1
    with pytest.raises(dfu.ProtocolError):
        job.advance("next")
    monkeypatch.setattr(server, "simulation_session", None)
    owner = ("network", "user")
    start = server.simulation_action(owner, None, "next", blob)
    with pytest.raises(server.HTTPException):
        server.simulation_action(("network", "other"), start["token"], "next")
    step = server.simulation_action(owner, start["token"], "next")
    with pytest.raises(server.HTTPException):
        server.simulation_action(owner, start["token"], "next")
    assert (
        server.simulation_action(owner, step["token"], "cancel")["state"] == "cancelled"
    )
    assert server.simulation_session is None


def test_expired_simulation_cannot_resume(monkeypatch):
    monkeypatch.setattr(server, "simulation_session", None)
    owner = ("gateway", "admin")
    result = server.simulation_action(owner, None, "next", synthetic(monkeypatch))
    with monkeypatch.context() as m:
        m.setattr(server.time, "monotonic", lambda: float("inf"))
        with pytest.raises(server.HTTPException):
            server.simulation_action(owner, result["token"], "next")
    assert server.simulation_session is None
