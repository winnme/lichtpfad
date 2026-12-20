"""Offline Spot ONE SC rehearsal. No Bluetooth, network or filesystem I/O."""

import hashlib
import io
import json
import struct
import zipfile
import zlib

SIZE = 251928
SHA256 = "85ac24fb2e2cde0fdec3b3220e2ddae3cba1ffb9b49c384305691cab966a9093"
SERVICE = "0000fe59-0000-1000-8000-00805f9b34fb"
LEGACY = "00001530-1212-efde-1523-785feabcd123"
EXPERIMENTAL = "8e400001-f315-4f60-9fb8-838830daea50"
CONTROL, PACKET, UNBONDED, BONDED = (
    f"8ec9000{i}-f315-4f60-9fb8-838830daea50" for i in range(1, 5)
)


def advertisement(name, raw):
    """Steinel Connect 4.2.3 j53.b, after the 0x0563 manufacturer ID."""
    if len(raw) < 2 or int.from_bytes(raw[:2], "little") != 6999:
        return None
    boot = name == "SfuTg"
    if len(raw) < 5:
        return None
    hw = 5 if boot else 6
    fingerprint = 3 if boot else 7
    return {
        "mode": "SfuTg" if boot else "application",
        "firmware": None if boot else ".".join(map(str, raw[2:5])),
        "bootloader": (raw[2 if boot else 5] or None) if len(raw) > 5 or boot else None,
        "hardware": (raw[hw] or None) if len(raw) > hw else None,
        "hash_id": (
            int.from_bytes(raw[fingerprint : fingerprint + 2], "little") or None
        )
        if len(raw) >= fingerprint + 2
        else None,
    }


def gatt_profile(services):
    """Only recognize the two secure characteristics on the same FE59 service."""
    for char, mode in ((BONDED, "bonded"), (UNBONDED, "buttonless")):
        if any(
            uuid == SERVICE and {"write", "indicate"}.issubset(chars.get(char, []))
            for uuid, chars in services
        ):
            return mode
    for uuid, chars in services:
        if (
            uuid == SERVICE
            and "write" in chars.get(CONTROL, [])
            and "notify" in chars[CONTROL]
            and "write-without-response" in chars.get(PACKET, [])
        ):
            return "secure"
    for uuid, chars in services:
        if uuid == LEGACY:
            return "legacy"
    for uuid, chars in services:
        if uuid == EXPERIMENTAL and {"write", "notify"}.issubset(
            chars.get(EXPERIMENTAL, [])
        ):
            return "experimental"
    return "unknown"


def package(blob):
    # Pin before opening ZIP. The reference has exactly three stored entries.
    if len(blob) != SIZE or hashlib.sha256(blob).hexdigest() != SHA256:
        raise ValueError("Unsupported SFU")
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        app = manifest["manifest"]["application"]
        image = archive.read(app["bin_file"])
        init = archive.read(app["dat_file"])
    check_init(init, image)
    return init, image


def check_init(init, image):
    # Strictly match the single signed command layout of the pinned SFU.
    # Nordic dfu-cc.proto encodes the application digest in reverse byte order.
    header = bytes.fromhex(
        "128b010a450801124108945510341a02cb0120002800300038acab0f422408031220"
    )
    trailer = bytes.fromhex("480052040800120010001a40")
    if (
        len(image) != 251308
        or len(init) != 142
        or init[:-64] != header + hashlib.sha256(image).digest()[::-1] + trailer
    ):
        raise ValueError("Invalid application init command")


class ProtocolError(ValueError):
    """An incomplete or unexpected transaction cannot proceed to execution."""


class VirtualBootloader:
    """A fresh in-memory Nordic Secure DFU peripheral, without radio access."""

    def __init__(self, block_size=4096):
        self.limits = {1: 256, 2: block_size}
        self.committed = {1: bytearray(), 2: bytearray()}
        self.pending = bytearray()
        self.expected = 0
        self.kind = 0
        self.executions = 0
        self.packets = 0

    def control(self, frame):
        op = frame[0]
        reply = bytes([0x60, op, 1])
        if frame == b"\x02\x00\x00":
            return reply
        if (
            op == 6
            and len(frame) == 2
            and frame[1] in self.limits
            and not self.expected
        ):
            self.kind = frame[1]
            data = self.committed[self.kind]
            return reply + struct.pack(
                "<III", self.limits[self.kind], len(data), zlib.crc32(data)
            )
        if not self.kind:
            raise ProtocolError("Select required")
        data = self.committed[self.kind]
        if op == 1 and len(frame) == 6 and frame[1] == self.kind and not self.expected:
            size = int.from_bytes(frame[2:], "little")
            if not 0 < size <= self.limits[self.kind] or (
                self.kind == 2 and not self.committed[1]
            ):
                raise ProtocolError("Invalid object")
            self.expected = size
            return reply
        if frame == b"\x03" and self.expected:
            return reply + struct.pack(
                "<II",
                len(data) + len(self.pending),
                zlib.crc32(self.pending, zlib.crc32(data)),
            )
        if frame == b"\x04" and self.expected and len(self.pending) == self.expected:
            data.extend(self.pending)
            self.pending.clear()
            self.expected = 0
            self.executions += 1
            return reply
        raise ProtocolError("Unexpected control request")

    def packet(self, part):
        if not part or len(part) > 20 or len(self.pending) + len(part) > self.expected:
            raise ProtocolError("Invalid packet")
        self.pending.extend(part)
        self.packets += 1


def transfer(peer, init, image, *, resume=False, batch=None):
    """Encode the control point and packet streams. Resume only verified, committed virtual objects."""

    def exchange(frame, length=0):
        response = peer.control(frame)
        if len(response) != length + 3 or response[:3] != bytes([0x60, frame[0], 1]):
            raise ProtocolError("Missing or negative acknowledgement")
        return response[3:]

    exchange(b"\x02\x00\x00")
    for kind, payload in ((1, init), (2, image)):
        limit, offset, crc = struct.unpack("<III", exchange(bytes([6, kind]), 12))
        if (
            not 1 <= limit <= 65536
            or (not resume and offset)
            or offset > len(payload)
            or (offset != len(payload) and offset % limit)
            or zlib.crc32(payload[:offset]) != crc
            or (resume and peer.committed[kind] != payload[:offset])
            or (kind == 1 and len(payload) > limit)
        ):
            raise ProtocolError("Unknown object state")
        for pos in range(offset, len(payload), limit):
            if kind == 2 and batch is not None:
                if not batch:
                    return
                batch -= 1
            block = payload[pos : pos + limit]
            exchange(struct.pack("<BBI", 1, kind, len(block)))
            for start in range(0, len(block), 20):
                peer.packet(block[start : start + 20])
            crc = zlib.crc32(block, crc)
            if exchange(b"\x03", 8) != struct.pack("<II", pos + len(block), crc):
                raise ProtocolError("Offset or CRC mismatch")
            exchange(b"\x04")


class _LinkLoss(Exception):
    pass


class _UnstableReceiver(VirtualBootloader):
    """Disconnect once per data object before Execute, retaining only committed bytes."""

    def __init__(self):
        super().__init__()
        self.interruptions = []

    def packet(self, part):
        super().packet(part)
        offset = len(self.committed[2])
        if self.kind == 2 and (
            not self.interruptions or self.interruptions[-1] != offset
        ):
            self.interruptions.append(offset)
            self.pending.clear()
            self.expected = 0
            raise _LinkLoss


def rehearse_recovery(blob):
    init, image = package(blob)
    peer = _UnstableReceiver()
    count = (len(image) + peer.limits[2] - 1) // peer.limits[2]
    for attempt in range(count + 1):
        try:
            transfer(peer, init, image, resume=attempt > 0)
        except _LinkLoss:
            continue
        if len(peer.interruptions) != count:
            raise ProtocolError("Incomplete reconnect coverage")
        return report(peer, init, image) | {
            "reconnections": count,
            "block_bytes": peer.limits[2],
        }
    raise ProtocolError("Retry limit reached")


def rehearse(blob):
    init, image = package(blob)
    peer = VirtualBootloader()
    transfer(peer, init, image)
    return report(peer, init, image)


def report(peer, init, image):
    if peer.committed != {1: init, 2: image}:
        raise ProtocolError("Incomplete simulation")
    return {
        "simulation": True,
        "install": False,
        "version": "1.9.0",
        "sha256": SHA256,
        "image_bytes": len(image),
        "init_bytes": len(init),
        "objects": peer.executions,
        "packets": peer.packets,
        "crc32": f"{zlib.crc32(image):08x}",
    }


class Rehearsal:
    """Hold only one in-memory receiver. The caller serializes access."""

    def __init__(self, blob):
        self.init, self.image = package(blob)
        self.peer = VirtualBootloader()
        self.events = []
        self.closed = False

    def advance(self, action):
        if self.closed or action not in ("next", "interrupt", "cancel"):
            raise ProtocolError("Invalid simulation action")
        if action == "cancel":
            self.closed = True
            return {"simulation": True, "install": False, "state": "cancelled"}
        if action == "interrupt":
            # Simulate link loss after a packet but before Execute. Reconnect
            # to a virtual receiver that retained only committed objects.
            peer = self.peer
            pos = len(peer.committed[2])
            if self.events and self.events[-1]["offset"] == pos:
                raise ProtocolError("Resume before another interruption")
            if not pos or pos >= len(self.image):
                raise ProtocolError("No checkpoint")
            block = self.image[pos : pos + peer.limits[2]]
            peer.control(struct.pack("<BBI", 1, 2, len(block)))
            peer.packet(block[:20])
            peer.pending.clear()
            peer.expected = 0
            self.events.append({"offset": pos, "state": "interrupted"})
        else:
            transfer(self.peer, self.init, self.image, resume=True, batch=8)
        done = len(self.peer.committed[2])
        if done == len(self.image):
            self.closed = True
            result = report(self.peer, self.init, self.image)
            self.events.append({"offset": done, "state": "verified"})
        else:
            result = {
                "simulation": True,
                "install": False,
                "image_bytes": len(self.image),
            }
        return result | {
            "received": done,
            "events": self.events,
            "state": "verified"
            if self.closed
            else "interrupted"
            if action == "interrupt"
            else "running",
        }
