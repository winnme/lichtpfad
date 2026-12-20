"""Access payload fixtures independent of the simulator's shared implementation."""

import re
from pathlib import Path

import pytest

import vendor_codec as codec

BLOCKED = {0x07, 0x16}
LISTS = {0x29, 0x2C, 0x2F}
FIELDS = set(range(1, 56)) - {0x24, 0x25, 0x26}


def test_complete_catalog_matches_gateway_without_mutable_shared_state():
    root = Path(__file__).resolve().parents[2]
    source = (root / "esphome/components/steinel_mesh/vendor_catalog.h").read_text()
    rows = codec.catalog()
    assert len(rows) == 52
    assert {r["field"] for r in rows} == FIELDS
    assert {r["field"] for r in rows if not r["encodable"]} == BLOCKED
    assert [(r["field"], r["name"], r["decoder"]) for r in rows] == [
        (int(field, 16), name, decoder)
        for field, name, decoder in re.findall(
            r'\{(0x[\dA-F]{4}), "(\w+)", "([\w.]+)"\}', source
        )
    ]
    rows[0]["maximum"] = 100
    assert codec.catalog()[0]["maximum"] == 1


@pytest.mark.parametrize(
    ("field", "value", "wire"),
    [
        (0x05, 1, "050001"),
        (0x0B, 65535, "0b00ffff"),
        (0x0C, 2, "0c0002"),
        (0x08, 30, "0800307500"),
        (0x14, 120, "1400c0d401"),
        (0x17, 20, "1700d00700"),
        (0x21, 0x1234, "21003412"),
        (0x20, 1, "200001"),
        (0x1F, 254, "1f00fe00"),
        (0x19, 0xC123, "190023c1"),
        (0x2B, 0x4567, "2b006745"),
    ],
)
def test_access_examples(field, value, wire):
    assert codec.get_pdu(field) == bytes.fromhex("c46305" + wire[:4])
    assert codec.set_pdu(field, value) == bytes.fromhex("c56305" + wire)
    status = bytes.fromhex("c76305" + wire)
    assert codec.status_pdu(field, value) == status
    assert codec.decode_status(field, status) == value


@pytest.mark.parametrize("row", codec.catalog(), ids=lambda row: row["name"])
def test_per_property_domains_and_absent_status(row):
    field = row["field"]
    header = bytes((0xC7, 0x63, 0x05, field, 0))
    assert codec.status_pdu(field, None) == header
    assert codec.decode_status(field, header) is None
    assert codec.get_pdu(field) == bytes((0xC4, 0x63, 0x05, field, 0))
    if field in BLOCKED:
        assert row["reason"] and row["width"] is None
        for raw in (b"\x00", b"\x00\x00", bytes(10)):
            with pytest.raises(ValueError):
                codec.decode_status(field, header + raw)
        with pytest.raises(ValueError):
            codec.set_pdu(field, 1)
        with pytest.raises(ValueError):
            codec.status_pdu(field, 1)
        return
    low, high, width = row["minimum"], row["maximum"], row["width"]
    assert not row["reason"]
    if field in LISTS:
        assert row["codec"] == "address_list"
        assert (low, high, width, row["min_count"], row["max_count"]) == (
            1,
            32767,
            10,
            0,
            5,
        )
        for members in ([], [1], [1, 32767, 4, 3, 2]):
            assert (
                codec.decode_status(field, codec.status_pdu(field, members)) == members
            )
        assert codec.decode_status(field, header + bytes(10)) == []
        return
    for value in (low, (low + high) // 2, high):
        raw = codec.encode_value(field, value)
        assert len(raw) == width
        assert codec.decode_value(field, codec.set_pdu(field, value)[5:]) == value
        assert codec.decode_status(field, header + raw) == value
        for bad in (raw[:-1], raw + b"\x00", bytearray(raw), None):
            with pytest.raises(ValueError):
                codec.decode_value(field, bad)
    for invalid in (low - 1, high + 1, None, True, False, 1.0, "1", []):
        with pytest.raises(ValueError):
            codec.set_pdu(field, invalid)


@pytest.mark.parametrize(
    "field", [0, -1, 36, 37, 38, 56, 65536, True, "5", 5.0, None, []]
)
def test_unknown_property_is_never_an_opcode_argument(field):
    with pytest.raises(ValueError):
        codec.get_pdu(field)
    with pytest.raises(ValueError):
        codec.set_pdu(field, 1)
    with pytest.raises(ValueError):
        codec.decode_status(field, b"")


@pytest.mark.parametrize(
    "wire",
    [
        "c46305050001",
        "c56305050001",
        "c70563050001",
        "c76305060001",
        "c76305000501",
        "c7630505",
        "c76305050002",
        "c7630505000100",
    ],
)
def test_mismatched_response_rejected(wire):
    with pytest.raises(ValueError):
        codec.decode_status(5, bytes.fromhex(wire))


@pytest.mark.parametrize(
    ("field", "wire"),
    [
        (0x0C, "03"),
        (0x31, "02"),
        (0x19, "0001"),
        (0x28, "0180"),
        (0x15, "ffff"),
        (0x08, "010000"),
        (0x22, "630000"),
        (0x17, "ffffff"),
        (0x13, "ffffff"),
    ],
)
def test_reject_out_of_domain_and_fractional_status_without_rounding(field, wire):
    with pytest.raises(ValueError):
        codec.decode_value(field, bytes.fromhex(wire))


# Independent C5 fixtures transcribed from the adapter families in pz6.g.
# Keep complete wire strings so swapped property IDs and endian errors fail
# even when the simulator and Manager agree on the same faulty encoder.
VECTORS = {
    0x01: (1, "c56305010001"),
    0x02: (1, "c56305020001"),
    0x03: (1, "c56305030001"),
    0x04: (1, "c56305040001"),
    0x05: (1, "c56305050001"),
    0x06: (1, "c56305060001"),
    0x08: (30, "c563050800307500"),
    0x09: (0x1234, "c5630509003412"),
    0x0A: (0x1234, "c563050a003412"),
    0x0B: (65535, "c563050b00ffff"),
    0x0C: (2, "c563050c0002"),
    0x0D: (1, "c563050d0001"),
    0x0E: (1, "c563050e0001"),
    0x0F: (0x1234, "c563050f003412"),
    0x10: (0x1234, "c5630510003412"),
    0x11: (2, "c56305110002"),
    0x12: (2, "c56305120002"),
    0x13: (120, "c563051300c0d401"),
    0x14: (30, "c563051400307500"),
    0x15: (0x1234, "c5630515003412"),
    0x17: (20, "c563051700d00700"),
    0x18: (0x1234, "c5630518003412"),
    0x19: (0xC123, "c56305190023c1"),
    0x1A: (0x1234, "c563051a003412"),
    0x1B: (0x1234, "c563051b003412"),
    0x1C: (0x1234, "c563051c003412"),
    0x1D: (0x1234, "c563051d003412"),
    0x1E: (0x1234, "c563051e003412"),
    0x1F: (0x1234, "c563051f003412"),
    0x20: (1, "c56305200001"),
    0x21: (0x1234, "c5630521003412"),
    0x22: (20, "c563052200d00700"),
    0x23: (1000, "c563052300a08601"),
    0x27: (0x1234, "c5630527003412"),
    0x28: (0x1234, "c5630528003412"),
    0x29: ([1, 4660], "c56305290001003412000000000000"),
    0x2A: (0x1234, "c563052a003412"),
    0x2B: (0x1234, "c563052b003412"),
    0x2C: ([], "c563052c0000000000000000000000"),
    0x2D: (0x1234, "c563052d003412"),
    0x2E: (0x1234, "c563052e003412"),
    0x2F: ([32767, 1, 2, 3, 4], "c563052f00ff7f0100020003000400"),
    0x30: (1, "c56305300001"),
    0x31: (1, "c56305310001"),
    0x32: (1, "c56305320001"),
    0x33: (0x1234, "c5630533003412"),
    0x34: (0x1234, "c5630534003412"),
    0x35: (1, "c56305350001"),
    0x36: (1, "c56305360001"),
    0x37: (1, "c56305370001"),
}


def test_every_supported_property_has_an_independent_access_fixture():
    assert VECTORS.keys() == FIELDS - BLOCKED
    for field, (value, wire) in VECTORS.items():
        assert codec.get_pdu(field) == bytes.fromhex("c4" + wire[2:10])
        assert codec.set_pdu(field, value) == bytes.fromhex(wire)
        assert codec.decode_status(field, bytes.fromhex("c7" + wire[2:])) == value


@pytest.mark.parametrize("field", sorted(LISTS))
def test_noncanonical_members_rejected(field):
    for members in (
        None,
        1,
        (1,),
        [True],
        [0],
        [-1],
        [1, 1],
        [1, 2, 3, 4, 5, 6],
        [0x8000],
        [[]],
    ):
        with pytest.raises(ValueError):
            codec.set_pdu(field, members)
    for wire in (
        "0100",
        "01000000020000000000",
        "01000100000000000000",
        "00800000000000000000",
        "0000000000000000000000",
    ):
        with pytest.raises(ValueError):
            codec.decode_status(
                field, bytes((0xC7, 0x63, 5, field, 0)) + bytes.fromhex(wire)
            )
