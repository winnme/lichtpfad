#pragma once
#include <cstring>
#include <cstdint>
namespace esphome::steinel_mesh::protocol {
struct VendorProperty { uint16_t id; const char *name; const char *decoder; };
inline constexpr VendorProperty VENDOR_V1[] = {
    {0x0001, "CONDITIONAL_LUX_MEASUREMENT", "iq3.f"},
    {0x0002, "CL_DEACTIVATE", "iq3.f"},
    {0x0003, "PRESENTATION_OFF_ENABLE", "iq3.f"},
    {0x0004, "PRESENTATION_ON_ENABLE", "iq3.f"},
    {0x0005, "ECO_MODE_ENABLE", "iq3.f"},
    {0x0006, "NEIGHBOURGROUPS_ENABLE", "iq3.f"},
    {0x0007, "NEIGHBOURGROUP_ON_LIGHTNESS", "iq3.f"},
    {0x0008, "KINDERGARTEN_FUNKTION_TIME", "pgc"},
    {0x0009, "BACKLIGHT_RUN_ON", "hd8"},
    {0x000A, "BACKLIGHT_BASELIGHT", "hd8"},
    {0x000B, "BACKLIGHT_NEIGHBOURGROUP_ON", "hd8"},
    {0x000C, "BASELIGHT_SETTING", "p23"},
    {0x000D, "IMPULE_MODE_ENABLE", "iq3.f"},
    {0x000E, "TAGBETRIEB", "iq3.f"},
    {0x000F, "LUX_TEACH_SCENE_NUMBER", "v51"},
    {0x0010, "TEST_MODE_SCENE_NUMBER", "v51"},
    {0x0011, "BRIGHTNESS_SWITCH_OFF", "p23"},
    {0x0012, "HLK_OUTPUT_ACTIVE", "p23"},
    {0x0013, "HLK_DELAY_TIME", "pgc"},
    {0x0014, "HLK_SWITCH_ON_DELAY", "pgc"},
    {0x0015, "ACTIVE_SCENE_NUMBER", "v51"},
    {0x0016, "NIGHTMATIC_MODE", "iq3.f"},
    {0x0017, "CONSTANT_LIGHT_HYSTERESIS", "ip4"},
    {0x0018, "DC_MODE_LIGHTNESS", "hd8"},
    {0x0019, "OWN_GROUP_ADDRESS", "v51"},
    {0x001A, "SUB_SCENE_1_LIGHTNESS", "hd8"},
    {0x001B, "SUB_SCENE_2_LIGHTNESS", "hd8"},
    {0x001C, "SUB_SCENE_3_LIGHTNESS", "hd8"},
    {0x001D, "SUB_SCENE_4_LIGHTNESS", "hd8"},
    {0x001E, "SUB_SCENE_5_LIGHTNESS", "hd8"},
    {0x001F, "DEFAULT_SCENE_NUMBER", "v51"},
    {0x0020, "CL_DIM_MODE", "p23"},
    {0x0021, "NM_DIM_MINIMUM_LIGHTNESS", "hd8"},
    {0x0022, "NM_DIM_LUX_THRESHOLD_MIN", "ip4"},
    {0x0023, "NM_DIM_LUX_THRESHOLD_MAX", "ip4"},
    {0x0027, "FOLDING_DOOR1_SCENE_NUMBER", "v51"},
    {0x0028, "FOLDING_DOOR1_LIGHT_SENSOR_ADDRESS", "v51"},
    {0x0029, "FOLDING_DOOR1_MEMBER_ADDRESSES", "sg0"},
    {0x002A, "FOLDING_DOOR2_SCENE_NUMBER", "v51"},
    {0x002B, "FOLDING_DOOR2_LIGHT_SENSOR_ADDRESS", "v51"},
    {0x002C, "FOLDING_DOOR2_MEMBER_ADDRESSES", "sg0"},
    {0x002D, "FOLDING_DOOR3_SCENE_NUMBER", "v51"},
    {0x002E, "FOLDING_DOOR3_LIGHT_SENSOR_ADDRESS", "v51"},
    {0x002F, "FOLDING_DOOR3_MEMBER_ADDRESSES", "sg0"},
    {0x0030, "LABORATORY_FUNCTION", "iq3.f"},
    {0x0031, "SMOOTH_SCENE_TRANSITION", "p23"},
    {0x0032, "MANUAL_OVERWRITE_PROTECT_ENABLE", "iq3.f"},
    {0x0033, "MAX_LIGHTNESS", "hd8"},
    {0x0034, "MIN_LIGHTNESS", "hd8"},
    {0x0035, "PB_IGNORE_MIN_MAX_LIGHTNESS_ENABLE", "iq3.f"},
    {0x0036, "BRIGHTNESS_INDEPENDENT_NEIGHBOR_GROUP_FUNCTION_ENABLE", "iq3.f"},
    {0x0037, "BASELIGHT_AFTER_SUBSCENE_END_ENABLE", "iq3.f"},
};
static_assert(sizeof(VENDOR_V1) / sizeof(VENDOR_V1[0]) == 52);

inline bool vendor_property(uint16_t id) {
  for (const auto &p : VENDOR_V1) if (p.id == id) return true;
  return false;
}
inline uint8_t lc_width(uint16_t id) {
  if (id < 0x2B || id > 0x3C) return 0;
  if (id <= 0x2D || id >= 0x36) return 3;
  if (id <= 0x30) return 2;
  return id == 0x31 ? 1 : 4;
}
inline bool lc_writable(uint16_t property, uint32_t value) {
  switch (lc_width(property)) {
    case 1: return value <= 200;
    case 2: return value <= 65535;
    case 3: return value < 0xFFFFFF;
    default: return false;  // No raw floating-point writes.
  }
}
struct PropertyRead {
  enum State : uint8_t { IDLE, QUEUED, SENT, VALUE, EMPTY, FAILED, TIMEOUT };
  uint32_t id{}, started{};
  uint16_t address{}, property{};
  State state{};
  uint8_t length{}, bytes[32]{};
  bool standard{}, writing{};
  uint32_t desired{};
  bool can_apply(uint32_t now, uint32_t proof, uint16_t element, uint16_t key,
                 uint32_t before, uint32_t after) const {
    if (!standard || state != VALUE || now - started > 60000 || id != proof ||
        address != element || property != key || length != lc_width(key) ||
        !lc_writable(key, before) || !lc_writable(key, after)) return false;
    uint32_t actual = 0;
    for (size_t i = 0; i < length; ++i) actual |= uint32_t(bytes[i]) << (8 * i);
    return actual == before;
  }
  bool busy() const { return state == QUEUED || state == SENT; }
  bool status(uint16_t source, const uint8_t *data, size_t size) {
    if (standard || state != SENT || source != address || (size && !data)) return false;
    if (property) {
      if (size < 2 || (data[0] | (data[1] << 8)) != property) return false;
      size -= 2;
      data += 2;
    }
    if (size > sizeof(bytes)) state = FAILED;
    else {
      length = size;
      if (length) std::memcpy(bytes, data, length);
      state = length ? VALUE : EMPTY;
    }
    return true;
  }
};
}  // namespace esphome::steinel_mesh::protocol
