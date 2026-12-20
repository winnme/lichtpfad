#pragma once
#include "mesh_protocol.h"
#include <cstring>

namespace esphome::steinel_mesh::bootstrap {
// Wire fields are explicitly little endian. No ESP object layout, selection,
// replay state, or Bluetooth sequence counter crosses the trust boundary.
struct Plan {
  protocol::Catalog catalog{};
  std::array<uint8_t,16> net_key{}, app_key{};
  uint16_t net_index{}, app_index{}, sender{}, anchor{};
  uint32_t iv{};
  char name[48]{};
};

inline bool decode(const uint8_t *p, size_t n, const std::array<uint8_t,16> &mesh, Plan &out) {
  constexpr size_t HEADER = 4+2+2+2+4+16+16+48+128+1;
  constexpr size_t ROW = 2+2+2+2+1+16+16+48+8*4;
  if (!p || n < HEADER || std::memcmp(p, "LPM1", 4) || !p[HEADER-1] ||
      p[HEADER-1] > protocol::MAX_NODES || n != HEADER + ROW*p[HEADER-1]) return false;
  p += 4;
  auto word = [&]() -> uint16_t {
    const auto v = uint16_t(p[0] | p[1]<<8);
    p += 2;
    return v;
  };
  auto copy = [&](auto &field) { std::memcpy(&field, p, sizeof(field)); p += sizeof(field); };
  out.net_index = word(); out.app_index = word(); out.sender = word();
  out.iv = word(); out.iv |= uint32_t(word())<<16;
  copy(out.net_key); copy(out.app_key); copy(out.name);
  const std::array<uint8_t,16> empty{};
  if (!protocol::unicast(out.sender) || out.net_index > 4095 || out.app_index > 4095 ||
      mesh == empty || out.net_key == empty || out.app_key == empty || out.name[47]) return false;
  auto &catalog = out.catalog;
  catalog.mesh_uuid = mesh;
  for (auto &scene : catalog.reserved.numbers) scene = word();
  catalog.count = *p++;
  out.anchor = UINT16_MAX;
  for (size_t i=0; i<catalog.count; ++i) {
    auto &node = catalog.nodes[i];
    node.address = word(); node.company_id = word(); node.product_id = word(); node.scene = word();
    node.element_count = *p++;
    copy(node.uuid); copy(node.device_key); copy(node.name);
    if (!node.element_count || node.element_count > protocol::MAX_ELEMENTS || node.name[47] ||
        node.uuid == empty || node.device_key == empty ||
        (out.sender >= node.address && out.sender < node.address + node.element_count)) return false;
    for (size_t j=0; j<i; ++j) if (catalog.nodes[j].uuid == node.uuid) return false;
    for (size_t j=0; j<protocol::MAX_ELEMENTS; ++j) {
      auto &e = node.elements[j];
      e.capabilities = word(); e.sensor_group = word();
      if (j >= node.element_count && (e.capabilities || e.sensor_group)) return false;
      if (e.sensor_group && (!protocol::group(e.sensor_group) || !(e.capabilities & protocol::SENSOR))) return false;
      e.app_key = (e.capabilities & ~protocol::LC_SETUP_UNBOUND) ? out.app_index : protocol::UNKNOWN_BINDING;
      if ((e.capabilities & (protocol::ONOFF | protocol::LIGHTNESS | protocol::LC | protocol::SENSOR)) &&
          (out.anchor == UINT16_MAX || node.address < catalog.nodes[out.anchor].address)) out.anchor = i;
    }
    node.selected = false;
    node.nightmatiq = (node.product_id == 0x1DCE || std::strstr(node.name,"IS Digi NM")) &&
        protocol::element_with(node,protocol::ONOFF)==0 && protocol::element_with(node,protocol::LC)==1 &&
        protocol::element_with(node,protocol::SENSOR)==2 && protocol::element_with(node,protocol::SCENE)==0;
  }
  return out.anchor != UINT16_MAX && protocol::valid_catalog(catalog);
}
}  // namespace esphome::steinel_mesh::bootstrap
