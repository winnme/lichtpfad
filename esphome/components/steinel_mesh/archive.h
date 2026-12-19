#pragma once
#include <string>
#include <type_traits>

#include "group_protocol.h"
#include "schedule.h"

namespace esphome::steinel_mesh {
// Versioned little-endian fields. Never serialize a Catalog, struct padding or a Device Key.
struct Archive {
  std::string bytes;
  bool reading{}, valid{true};
  size_t cursor{};
  uint8_t order[16]{}, count{};
  static uint32_t checksum(const std::string& data) {
    uint32_t crc = ~0u;
    for (unsigned char c : data) {
      crc ^= c;
      for (int k = 0; k < 8; ++k) crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
    }
    return ~crc;
  }
  template <class T>
  void field(T& v) {
    uint32_t value = 0;
    for (size_t i = 0; i < sizeof(T); ++i) {
      for (int shift : {4, 0}) {
        if (reading) {
          if (cursor >= bytes.size()) {
            valid = false;
            return;
          }
          char c = bytes[cursor++];
          if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) {
            valid = false;
            return;
          }
          value |= uint32_t(c <= '9' ? c - '0' : c - 'a' + 10) << (8 * i + shift);
        } else
          bytes += "0123456789abcdef"[(uint32_t(v) >> (8 * i + shift)) & 15];
      }
    }
    if (reading) v = T(value);
  }
  void name(char* text) {
    bool end = false;
    for (int i = 0; i < 32; ++i) {
      if (!reading && end) text[i] = 0;
      field(text[i]);
      unsigned char c = text[i];
      if (!c)
        end = true;
      else if (end || c < 32 || c == '"' || c == '\\')
        valid = false;
    }
    text[32] = 0;
    valid &= text[0] != 0;
  }
  void header(const groups::Identity& id, uint16_t page) {
    count = id.count;
    for (int i = 0; i < count; ++i) order[i] = i;
    std::sort(order, order + count, [&](int a, int b) { return id.ids[a] < id.ids[b]; });
    std::string ids;
    for (int i = 0; i < count; ++i) {
      const auto& uuid = id.ids[order[i]];
      if (uuid == std::array<uint8_t, 16>{} || (i && uuid == id.ids[order[i - 1]])) valid = false;
      ids.append(reinterpret_cast<const char*>(uuid.data()), 16);
    }
    auto expect = [&](auto v) {
      auto wanted = v;
      field(v);
      valid &= wanted == v;
    };
    expect(uint8_t(1));
    expect(page);
    for (auto byte : id.network) expect(byte);
    expect(id.app);
    expect(count);
    expect(checksum(ids));
  }
  bool complete() const { return valid && (!reading || cursor == bytes.size()); }
  void mask(uint16_t& bits) {
    uint16_t sorted = 0;
    for (int i = 0; i < count; ++i)
      if (bits & (1u << order[i])) sorted |= 1u << i;
    field(sorted);
    valid &= !(sorted >> count);
    bits = 0;
    for (int i = 0; i < count; ++i)
      if (sorted & (1u << i)) bits |= 1u << order[i];
  }
  void group(groups::Group& g) {
    name(g.name);
    field(g.address);
    valid &= protocol::group(g.address);
    bool any = false;
    for (int i = 0; i < count; ++i) {
      auto& role = g.roles[order[i]];
      field(role);
      any |= role != 0;
      valid &= role <= 15;
    }
    valid &= any;
  }
  void scene(groups::Scene& s) {
    name(s.name);
    field(s.number);
    mask(s.targets);
    valid &= s.number && s.targets;
    s.owned = 0;
  }
  void schedule(Schedule& s) {
    name(s.name);
    field(s.enabled);
    field(s.days);
    field(s.kind);
    uint8_t slot = s.slot;
    if (!reading && !s.kind)
      for (int i = 0; i < count; ++i)
        if (order[i] == s.slot) slot = i;
    field(slot);
    if (!s.kind && slot >= count) valid = false;
    s.slot = !s.kind && slot < count ? order[slot] : slot;
    field(s.action);
    field(s.solar);
    field(s.minute);
    field(s.brightness);
    field(s.offset);
    field(s.latitude);
    field(s.longitude);
    valid &= s.valid();
    if (reading) s.enabled = 0;
  }
  void recovery(uint16_t& address, groups::Backup& b) {
    auto& p = b.original;
    uint8_t credential = p.credential;
    field(address);
    field(b.direction);
    field(b.element);
    field(p.address);
    field(p.index);
    field(credential);
    field(p.ttl);
    field(p.period);
    field(p.transmit);
    valid &= protocol::group(address) && b.direction >= 1 && b.direction <= 2 && credential <= 1 &&
             (!p.address || protocol::group(p.address)) && p.index <= 4095;
    p.credential = credential;
  }
};
}  // namespace esphome::steinel_mesh
