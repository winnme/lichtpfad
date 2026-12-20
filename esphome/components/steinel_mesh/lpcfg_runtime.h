#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace esphome::steinel_mesh::runtime {

// The caller authenticates the archive and transport before decoding.
// This projection contains no sender credentials or Mesh key material.
constexpr size_t LIMIT = 16, HEADER = 29, ROW = 43;
using Id = std::array<uint8_t, 16>;

struct Product {
  Id id{};
  uint16_t address{}, group{}, scene{}, source{}, leader{}, motion{};
  uint8_t mode{}, main{}, base{}, constant{};
  uint16_t seconds{}, base_seconds{};
  uint32_t lux{};
  uint8_t elements{}, lux_mask{}, motion_mask{};

  bool owns(uint16_t element, uint8_t mask) const {
    return element >= address && element < address + elements && (mask & (1u << (element - address)));
  }
};

struct Plan {
  Id network{};
  uint64_t revision{};
  uint8_t count{};
  std::array<Product, LIMIT> products{};

  const Product *find(uint16_t address) const {
    for (unsigned i = 0; i < count; ++i)
      if (products[i].address == address) return &products[i];
    return nullptr;
  }
};

inline uint16_t word(const uint8_t *p) { return uint16_t(p[0] | (uint16_t(p[1]) << 8)); }

// Decode into a staging object. A failed parse always leaves count zero.
// Replacing a device requires separate commissioning, never an implicit remap.
inline bool decode(const uint8_t *p, size_t size, const uint8_t *archive_header,
                   const Plan *active, Plan &out) {
  if (&out == active) return false;
  out.count = 0;
  if (!p || !archive_header || size < HEADER || std::memcmp(p, "LPR1", 4) ||
      std::memcmp(archive_header, "LPCF", 4) || std::memcmp(p + 4, archive_header + 8, 24)) return false;
  std::memcpy(out.network.data(), p + 4, 16);
  out.revision = 0;
  for (unsigned i = 0; i < 8; ++i) out.revision |= uint64_t(p[20 + i]) << (8 * i);
  const unsigned count = p[28];
  if (!count || count > LIMIT || size != HEADER + count * ROW || out.network == Id{} ||
      !out.revision || (active && (active->network != out.network || active->count != count ||
                                  active->revision >= out.revision))) return false;
  p += HEADER;
  for (unsigned i = 0; i < count; ++i, p += ROW) {
    auto &r = out.products[i];
    std::memcpy(r.id.data(), p, 16);
    r.address = word(p + 16);
    r.group = word(p + 18);
    r.scene = word(p + 20);
    r.source = word(p + 22);
    r.leader = word(p + 24);
    r.motion = word(p + 26);
    r.mode = p[28];
    r.main = p[29];
    r.base = p[30];
    r.constant = p[31];
    r.seconds = word(p + 32);
    r.base_seconds = word(p + 34);
    r.lux = word(p + 36) | (uint32_t(word(p + 38)) << 16);
    r.elements = p[40];
    r.lux_mask = p[41];
    r.motion_mask = p[42];
    if (!r.elements || r.elements > 8 || r.address + r.elements > 0x8000 ||
        ((r.lux_mask | r.motion_mask) >> r.elements) ||
        (r.motion && !r.owns(r.motion, r.motion_mask))) return false;
    if (r.id == Id{} || !r.address || r.address >= 0x8000 || !r.scene ||
        r.group < 0xc000 || r.group > 0xfeff || (r.source != r.address && r.source != r.group) ||
        r.leader >= 0x8000 || r.motion >= 0x8000 || r.mode > 1 || r.main > 100 ||
        r.base > 100 || r.constant > 1 || r.seconds > 16777 || r.base_seconds > 16777 ||
        r.lux > 167772) return false;
    if (active) {
      const auto *old = active->find(r.address);
      if (!old || old->id != r.id || old->elements != r.elements ||
          old->lux_mask != r.lux_mask || old->motion_mask != r.motion_mask) return false;
    }
    for (unsigned j = 0; j < i; ++j) {
      const auto &prior = out.products[j];
      if ((prior.address < r.address + r.elements && r.address < prior.address + prior.elements) ||
          prior.id == r.id ||
          (prior.group == r.group && prior.leader != r.leader) ||
          (r.motion && prior.motion == r.motion)) return false;
    }
  }
  for (unsigned i = 0; i < count; ++i) {
    const auto &r = out.products[i];
    if (!r.leader) continue;
    bool found = false;
    for (unsigned j = 0; j < count; ++j) {
      const auto &owner = out.products[j];
      if (r.group == owner.group && owner.owns(r.leader, owner.lux_mask)) found = true;
    }
    if (!found) return false;
  }
  out.count = count;
  return true;
}
}  // namespace esphome::steinel_mesh::runtime
