#include "lpcfg_changes.h"
#include "lpcfg_store.h"
#include "mesh_protocol.h"
#include <cassert>
#include <iostream>
#include <mutex>
#include <string_view>

using namespace esphome::steinel_mesh;
using Identity = ConfigChanges::Id;

struct SteinelMesh {
  struct State { protocol::PendingControls controls; };
  std::array<State, protocol::MAX_NODES> node_states_{};
  std::mutex node_mutex_;
  protocol::Catalog catalog_;
  struct { Identity mesh_uuid{1}; } config_;
  void flush_changes_();
  std::string report();
};

// PRODUCTION_HELPERS

std::string SteinelMesh::report() {
  const std::string_view path = "/api/v2/config/changes";
  const int req = 0;
  auto send_json_ = [](int, int code, const char *) { return std::to_string(code); };
  std::string result = "{\"device\":\"001122334455\",\"network\":\"" +
                       hex_bytes(config_.mesh_uuid.data(), 16) + "\"";
  // PRODUCTION_RESPONSE
  return result + "}";
}

int main() {
  SteinelMesh gateway;
  gateway.catalog_.count = 1;
  auto &node = gateway.catalog_.nodes[0];
  node.address = 2;
  node.selected = true;
  node.uuid.fill(3);
  auto &controls = gateway.node_states_[0].controls;
  assert(!controls.observe(3, 2000, 100, 100));
  controls.begin(3, 3000, 200);
  assert(!controls.observe(3, 3000, 201, 201));
  controls.ready(3, 210);
  assert(!controls.observe(3, 3000, 209, 211));
  gateway.flush_changes_();
  assert(flash.empty());
  assert(controls.observe(3, 3000, 300, 300));
  assert(!controls.observe(4, 120000, 100, 300));
  controls.begin(4, 180000, 310);
  controls.ready(4, 320);
  assert(controls.observe(4, 180000, 330, 330));
  gateway.flush_changes_();
  assert(!controls.changed);
  const auto saved = flash;
  gateway.flush_changes_();
  assert(flash == saved);
  SteinelMesh reboot;
  std::cout << reboot.report();
  fail_commit = true;
  controls.begin(3, 4000, 340);
  controls.ready(3, 350);
  assert(controls.observe(3, 4000, 360, 360));
  gateway.flush_changes_();
  assert(gateway.report() == "503");
}
