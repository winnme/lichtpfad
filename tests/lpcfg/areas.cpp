#include "lpcfg_areas.h"
#include <cassert>
#include <iostream>
#include <string>

using namespace esphome::steinel_mesh;

struct State {
  bool was_available{true};
  uint32_t value_seen[7]{0,0,0,0,0,50,50};
  uint32_t stale_after{180}, lux{2321};
  int motion{0}, lux_element{3}, motion_element{2};
};

int main() {
  protocol::Catalog catalog;
  catalog.count = 2;
  for (int i = 0; i < 2; ++i) {
    auto &node = catalog.nodes[i];
    std::cin.read(reinterpret_cast<char *>(node.uuid.data()), 16);
    node.address = i ? 6 : 2;
    node.selected = true;
    node.element_count = 4;
    node.elements[2].capabilities = node.elements[3].capabilities = protocol::SENSOR;
    node.elements[2].sensor_group = 0xc000;
    node.elements[3].sensor_group = i ? 0 : 0xc001;
  }
  std::string input(std::istreambuf_iterator<char>(std::cin), {});
  const auto *p = reinterpret_cast<const uint8_t *>(input.data());
  areas::Plan plan;
  auto decode = [&] { return areas::decode(p, input.size(), catalog, plan); };
  for (size_t n = 0; n < input.size(); ++n) assert(!areas::decode(p, n, catalog, plan));
  assert(decode() && plan.count == 1);
  auto &area = plan.entries[0];
  assert(area.group == 0xc000 && area.lux_group == 0xc001 && area.motion_group == 0xc000);
  assert(area.lux_node == 0 && area.lux_offset == 3 && area.members == 3);
  assert(area.motion[0] == 3 && area.motion[1] == 3);
  State states[2];
  states[1].lux = 8888;
  states[1].motion = 1;
  auto value = areas::read(area, states, 100);
  assert(value.lux == 2321 && value.reachable && value.motion && !value.unknown);
  states[0].was_available = false;
  value = areas::read(area, states, 100);
  assert(value.lux == protocol::UNKNOWN_24 && !value.reachable && value.motion && value.unknown);
  states[0].was_available = true;
  states[0].lux_element = 2;
  states[1].motion_element = 3;
  value = areas::read(area, states, 100);
  assert(value.lux == protocol::UNKNOWN_24 && !value.motion && value.unknown);
  states[0].lux_element = 3;
  value = areas::read(area, states, 230);
  assert(value.lux == protocol::UNKNOWN_24 && !value.motion && value.unknown);
  catalog.nodes[1].selected = false;
  assert(!decode());
  catalog.nodes[1].selected = true;
  catalog.nodes[0].elements[3].sensor_group = 0xc000;
  assert(!decode());
  catalog.nodes[0].elements[3].sensor_group = 0xc001;
  catalog.nodes[1].uuid[0] ^= 1;
  assert(!decode());
  catalog.nodes[1].uuid[0] ^= 1;
  assert(decode());
  std::swap(catalog.nodes[0], catalog.nodes[1]);
  assert(decode() && area.lux_node == 1);
  for (size_t i = 0; i < input.size(); ++i) {
    input[i] ^= 0x7f;
    if ((i < 13 && i != 5) || i >= input.size() - 40) assert(!decode());
    input[i] ^= 0x7f;
  }
}
