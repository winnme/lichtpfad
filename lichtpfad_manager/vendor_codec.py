"""Strict offline subset of Connect 4.2.3-101, company 0563, model 1001.

The codec accepts integers and ordered unicast lists. A reversible local
representation gives no assurance that any specific device accepts a SET.
See docs/mesh-matrix.md for the two independent paths behind each entry.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class _Format:
    codec: str
    width: int | None
    minimum: int | None
    maximum: int | None
    scale: int = 1
    reason: str = ""


_FLAG = _Format("bool", 1, 0, 1)
_LIGHT = _Format("u16le", 2, 0, 65535)
_TWO = _Format("enum", 1, 0, 1)
_THREE = _Format("enum", 1, 0, 2)
_SECONDS = _Format("seconds", 3, 0, 16777, 1000)
_LUX = _Format("lux", 3, 0, 167772, 100)
_SCENE = _Format("scene", 2, 1, 65534)
_GROUP = _Format("group", 2, 0xC000, 0xFEFF)
_UNICAST = _Format("unicast", 2, 1, 0x7FFF)
_LIGHT_CONFLICT = _Format(
    "blocked", None, None, None, reason="lightness_boolean_conflict"
)
_MODE_CONFLICT = _Format("blocked", None, None, None, reason="enum_boolean_conflict")
_LIST = _Format("address_list", 10, 1, 0x7FFF)

Value = int | list[int]

# The SET adapter and STATUS decoder must agree independently.
_FIELDS = {
    0x0001: ("CONDITIONAL_LUX_MEASUREMENT", "iq3.f", _FLAG),
    0x0002: ("CL_DEACTIVATE", "iq3.f", _FLAG),
    0x0003: ("PRESENTATION_OFF_ENABLE", "iq3.f", _FLAG),
    0x0004: ("PRESENTATION_ON_ENABLE", "iq3.f", _FLAG),
    0x0005: ("ECO_MODE_ENABLE", "iq3.f", _FLAG),
    0x0006: ("NEIGHBOURGROUPS_ENABLE", "iq3.f", _FLAG),
    0x0007: ("NEIGHBOURGROUP_ON_LIGHTNESS", "iq3.f", _LIGHT_CONFLICT),
    0x0008: ("KINDERGARTEN_FUNKTION_TIME", "pgc", _SECONDS),
    0x0009: ("BACKLIGHT_RUN_ON", "hd8", _LIGHT),
    0x000A: ("BACKLIGHT_BASELIGHT", "hd8", _LIGHT),
    0x000B: ("BACKLIGHT_NEIGHBOURGROUP_ON", "hd8", _LIGHT),
    0x000C: ("BASELIGHT_SETTING", "p23", _THREE),
    0x000D: ("IMPULE_MODE_ENABLE", "iq3.f", _FLAG),
    0x000E: ("TAGBETRIEB", "iq3.f", _FLAG),
    0x000F: ("LUX_TEACH_SCENE_NUMBER", "v51", _SCENE),
    0x0010: ("TEST_MODE_SCENE_NUMBER", "v51", _SCENE),
    0x0011: ("BRIGHTNESS_SWITCH_OFF", "p23", _THREE),
    0x0012: ("HLK_OUTPUT_ACTIVE", "p23", _THREE),
    0x0013: ("HLK_DELAY_TIME", "pgc", _SECONDS),
    0x0014: ("HLK_SWITCH_ON_DELAY", "pgc", _SECONDS),
    0x0015: ("ACTIVE_SCENE_NUMBER", "v51", _SCENE),
    0x0016: ("NIGHTMATIC_MODE", "iq3.f", _MODE_CONFLICT),
    0x0017: ("CONSTANT_LIGHT_HYSTERESIS", "ip4", _LUX),
    0x0018: ("DC_MODE_LIGHTNESS", "hd8", _LIGHT),
    0x0019: ("OWN_GROUP_ADDRESS", "v51", _GROUP),
    0x001A: ("SUB_SCENE_1_LIGHTNESS", "hd8", _LIGHT),
    0x001B: ("SUB_SCENE_2_LIGHTNESS", "hd8", _LIGHT),
    0x001C: ("SUB_SCENE_3_LIGHTNESS", "hd8", _LIGHT),
    0x001D: ("SUB_SCENE_4_LIGHTNESS", "hd8", _LIGHT),
    0x001E: ("SUB_SCENE_5_LIGHTNESS", "hd8", _LIGHT),
    0x001F: ("DEFAULT_SCENE_NUMBER", "v51", _SCENE),
    0x0020: ("CL_DIM_MODE", "p23", _TWO),
    0x0021: ("NM_DIM_MINIMUM_LIGHTNESS", "hd8", _LIGHT),
    0x0022: ("NM_DIM_LUX_THRESHOLD_MIN", "ip4", _LUX),
    0x0023: ("NM_DIM_LUX_THRESHOLD_MAX", "ip4", _LUX),
    0x0027: ("FOLDING_DOOR1_SCENE_NUMBER", "v51", _SCENE),
    0x0028: ("FOLDING_DOOR1_LIGHT_SENSOR_ADDRESS", "v51", _UNICAST),
    0x0029: ("FOLDING_DOOR1_MEMBER_ADDRESSES", "sg0", _LIST),
    0x002A: ("FOLDING_DOOR2_SCENE_NUMBER", "v51", _SCENE),
    0x002B: ("FOLDING_DOOR2_LIGHT_SENSOR_ADDRESS", "v51", _UNICAST),
    0x002C: ("FOLDING_DOOR2_MEMBER_ADDRESSES", "sg0", _LIST),
    0x002D: ("FOLDING_DOOR3_SCENE_NUMBER", "v51", _SCENE),
    0x002E: ("FOLDING_DOOR3_LIGHT_SENSOR_ADDRESS", "v51", _UNICAST),
    0x002F: ("FOLDING_DOOR3_MEMBER_ADDRESSES", "sg0", _LIST),
    0x0030: ("LABORATORY_FUNCTION", "iq3.f", _FLAG),
    0x0031: ("SMOOTH_SCENE_TRANSITION", "p23", _TWO),
    0x0032: ("MANUAL_OVERWRITE_PROTECT_ENABLE", "iq3.f", _FLAG),
    0x0033: ("MAX_LIGHTNESS", "hd8", _LIGHT),
    0x0034: ("MIN_LIGHTNESS", "hd8", _LIGHT),
    0x0035: ("PB_IGNORE_MIN_MAX_LIGHTNESS_ENABLE", "iq3.f", _FLAG),
    0x0036: ("BRIGHTNESS_INDEPENDENT_NEIGHBOR_GROUP_FUNCTION_ENABLE", "iq3.f", _FLAG),
    0x0037: ("BASELIGHT_AFTER_SUBSCENE_END_ENABLE", "iq3.f", _FLAG),
}


def catalog() -> list[dict]:
    """Describe every known field, including diagnostic-only entries."""
    return [
        {
            "field": field,
            "name": name,
            "decoder": decoder,
            "codec": fmt.codec,
            "encodable": not fmt.reason,
            "reason": fmt.reason,
            "width": fmt.width,
            "minimum": fmt.minimum,
            "maximum": fmt.maximum,
            **({"min_count": 0, "max_count": 5} if fmt is _LIST else {}),
        }
        for field, (name, decoder, fmt) in _FIELDS.items()
    ]


def _lookup(field: int) -> _Format:
    if type(field) is not int or field not in _FIELDS:
        raise ValueError("unknown vendor property")
    return _FIELDS[field][2]


def encode_value(field: int, value: Value) -> bytes:
    fmt = _lookup(field)
    if fmt.reason:
        raise ValueError(fmt.reason)
    if fmt is _LIST:
        if type(value) is not list or len(value) > 5:
            raise ValueError("expected at most five member addresses")
        if any(
            type(n) is not int or not fmt.minimum <= n <= fmt.maximum for n in value
        ):
            raise ValueError("invalid unicast member")
        if len(set(value)) != len(value):
            raise ValueError("duplicate member")
        return b"".join(n.to_bytes(2, "little") for n in value).ljust(fmt.width, b"\0")
    if type(value) is not int or not fmt.minimum <= value <= fmt.maximum:
        raise ValueError("value outside supported integer range")
    return (value * fmt.scale).to_bytes(fmt.width, "little")


def decode_value(field: int, raw: bytes) -> Value:
    fmt = _lookup(field)
    if fmt.reason:
        raise ValueError(fmt.reason)
    if type(raw) is not bytes or len(raw) != fmt.width:
        raise ValueError("wrong vendor value width")
    if fmt is _LIST:
        words = [
            int.from_bytes(raw[i : i + 2], "little") for i in range(0, fmt.width, 2)
        ]
        members = [n for n in words if n]
        # The app skips zero slots. Refuse ambiguous padding in a reversible subset.
        if encode_value(field, members) != raw:
            raise ValueError("noncanonical member padding")
        return members
    value, remainder = divmod(int.from_bytes(raw, "little"), fmt.scale)
    if remainder or not fmt.minimum <= value <= fmt.maximum:
        raise ValueError("unsupported vendor status value")
    return value


def _header(opcode: int, field: int) -> bytes:
    _lookup(field)
    return bytes((opcode, 0x63, 0x05)) + field.to_bytes(2, "little")


def get_pdu(field: int) -> bytes:
    return _header(0xC4, field)


def set_pdu(field: int, value: Value) -> bytes:
    return _header(0xC5, field) + encode_value(field, value)


def status_pdu(field: int, value: Value | None) -> bytes:
    return _header(0xC7, field) + (b"" if value is None else encode_value(field, value))


def decode_status(field: int, pdu: bytes) -> Value | None:
    header = _header(0xC7, field)
    if type(pdu) is not bytes or not pdu.startswith(header):
        raise ValueError("unexpected opcode, company or property")
    raw = pdu[len(header) :]
    return decode_value(field, raw) if raw else None
