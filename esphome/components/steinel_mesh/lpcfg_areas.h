#pragma once

#include "mesh_protocol.h"
#include "lpcfg_runtime.h"

namespace esphome::steinel_mesh::areas {
// Publication groups are descriptive only. No command destination is
// inferred from a light sensor or from an area's switching address.
constexpr size_t LIMIT = 16;
constexpr size_t MAX_AREAS = 5 + LIMIT * (8 + 32 + 20);
constexpr size_t MAX_PLAIN = 6 + MAX_AREAS + runtime::HEADER + runtime::ROW * runtime::LIMIT;
constexpr size_t MAX_SEALED = MAX_PLAIN + 16 + 12 + 16;

struct Area {
  char name[33]{};
  uint16_t group{}, motion_group{}, lux_group{}, members{};
  uint8_t lux_node{255}, lux_offset{255};
  std::array<uint8_t, LIMIT> motion{};  // offset + 1, zero means absent
};
struct Plan {
  uint8_t count{};
  std::array<Area, LIMIT> entries{};
  runtime::Plan profiles{};
};

inline bool decode(const uint8_t *p, size_t n, const protocol::Catalog &catalog, Plan &plan) {
  plan.profiles.count = 0;
  if (n < 5 || n > MAX_AREAS || std::memcmp(p, "LPA1", 4) || !p[4] || p[4] > LIMIT ||
      catalog.count > LIMIT) return false;
  const auto *end = p + n;
  const unsigned count = p[4];
  p += 5;
  uint16_t used{};
  plan.count = 0;
  auto word = [](const uint8_t *s) { return uint16_t(s[0] | (uint16_t(s[1]) << 8)); };
  for (unsigned i = 0; i < count; ++i) {
    if (end - p < 8) return false;
    auto &a = plan.entries[i];
    a = Area{};
    a.group = word(p);
    a.motion_group = word(p + 2);
    a.lux_group = word(p + 4);
    const unsigned length = p[6], members = p[7];
    p += 8;
    if (!protocol::group(a.group) || (a.motion_group && !protocol::group(a.motion_group)) ||
        (a.lux_group && !protocol::group(a.lux_group)) || !length || length > 32 ||
        !members || members > LIMIT || size_t(end - p) < length + members * 20) return false;
    for (unsigned j = 0; j < i; ++j)
      if (a.group == plan.entries[j].group) return false;
    for (unsigned j = 0; j < length; ++j)
      if (p[j] < 32 || p[j] == '"' || p[j] == '\\') return false;
    std::memcpy(a.name, p, length);
    p += length;
    bool motion = false;
    for (unsigned j = 0; j < members; ++j, p += 20) {
      unsigned index = 0;
      while (index < catalog.count && catalog.nodes[index].address != word(p)) ++index;
      if (index == catalog.count || (used & (1u << index))) return false;
      const auto &node = catalog.nodes[index];
      if (!node.selected || node.uuid == std::array<uint8_t, 16>{} ||
          std::memcmp(node.uuid.data(), p + 2, 16)) return false;
      a.members |= 1u << index;
      used |= 1u << index;
      const auto sensor = [&](uint8_t offset) {
        return offset < node.element_count && offset < node.elements.size() &&
               (node.elements[offset].capabilities & protocol::SENSOR);
      };
      if (p[18] != 255) {
        if (!sensor(p[18]) || node.elements[p[18]].sensor_group != a.lux_group || a.lux_node != 255) return false;
        a.lux_node = index;
        a.lux_offset = p[18];
      }
      if (p[19] != 255) {
        if (!sensor(p[19]) || node.elements[p[19]].sensor_group != a.motion_group) return false;
        motion = true;
        a.motion[index] = p[19] + 1;
      }
    }
    if (bool(a.lux_group) != (a.lux_node != 255) || bool(a.motion_group) != motion) return false;
  }
  if (p != end) return false;
  plan.count = count;
  return true;
}

// LPA2 wraps the existing area map and a default profile for each member.
// Verify bindings against the installed catalog, independent of record order.
inline bool decode_profiles(const uint8_t *p, size_t n, const uint8_t *header,
                            const protocol::Catalog &catalog, Plan &plan) {
  if (n < 6 || n > MAX_PLAIN || std::memcmp(p, "LPA2", 4)) return false;
  const auto length = runtime::word(p + 4);
  if (length > n - 6 || !decode(p + 6, length, catalog, plan) ||
      !runtime::decode(p + 6 + length, n - 6 - length, header, nullptr, plan.profiles)) return false;
  size_t seen{};
  for (unsigned i = 0; i < plan.count; ++i) {
    const auto &area = plan.entries[i];
    const uint16_t leader = area.lux_group ? catalog.nodes[area.lux_node].address + area.lux_offset : 0;
    for (unsigned j = 0; j < catalog.count; ++j) {
      if (!(area.members & (1u << j))) continue;
      const auto &node = catalog.nodes[j];
      const auto *r = plan.profiles.find(node.address);
      const uint16_t motion = area.motion[j] ? node.address + area.motion[j] - 1 : 0;
      if (!r || r->id != node.uuid || r->group != area.group || r->elements != node.element_count ||
          r->leader != leader || r->motion != motion) return false;
      for (unsigned k = 0; k < r->elements; ++k)
        if (((r->motion_mask | r->lux_mask) & (1u << k)) &&
            !(node.elements[k].capabilities & protocol::SENSOR)) return false;
      ++seen;
    }
  }
  return seen == plan.profiles.count;
}

enum class Match : uint8_t { MATCH, UNKNOWN, DIFFERENT };

template<class State> Match compare(const State &s, uint32_t now, uint32_t lux, uint16_t seconds) {
  const auto fresh = [&](unsigned field) {
    return s.value_seen[field] && now - s.value_seen[field] < std::min<uint32_t>(180000, s.stale_after);
  };
  if (!s.was_available || !s.composition_checked || !s.composition_matches || s.controls.pending)
    return Match::UNKNOWN;
  const bool light = fresh(3) && s.threshold < protocol::UNKNOWN_24;
  const bool duration = fresh(4) && s.run_time < protocol::UNKNOWN_24;
  if ((light && s.threshold != lux * 100u) || (duration && s.run_time != seconds * 1000u))
    return Match::DIFFERENT;
  return light && duration ? Match::MATCH : Match::UNKNOWN;
}

struct Reading {
  bool reachable{true}, motion{}, unknown{};
  uint32_t lux{protocol::UNKNOWN_24};
};

template<class States> Reading read(const Area &area, const States &states, uint32_t now) {
  Reading out;
  for (unsigned i = 0; i < LIMIT; ++i) {
    if (!(area.members & (1u << i))) continue;
    const auto &s = states[i];
    out.reachable &= s.was_available;
    auto fresh = [&](unsigned field) {
      return s.was_available && s.value_seen[field] && now - s.value_seen[field] < s.stale_after;
    };
    if (area.lux_node == i && s.lux_element == area.lux_offset && fresh(5)) out.lux = s.lux;
    if (area.motion[i]) {
      if (!fresh(6) || s.motion_element + 1 != area.motion[i] || s.motion < 0)
        out.unknown = true;
      else
        out.motion |= s.motion == 1;
    }
  }
  return out;
}
}  // namespace esphome::steinel_mesh::areas
