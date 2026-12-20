"""Exercise device registration and Mesh startup across BLE and Wi-Fi delays."""

import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "esphome/components/steinel_mesh/steinel_mesh.cpp").read_text()
start = source.index(
    "  const bool auto_update_pending = this->load_auto_update_();",
    source.index("void SteinelMesh::setup()"),
)
end = source.index("\n}\n\nvoid SteinelMesh::dump_config()", start)
production = "void SteinelMesh::setup() {\n" + source[start:end] + "\n}\n"

production += source[
    source.index("void SteinelMesh::advance_mesh_start_()") : source.index(
        "void SteinelMesh::advance_mesh_remove_()"
    )
]
assert "esp_bluedroid_init(" not in source and "esp_bt_controller_init(" not in source

harness = r"""
#include "mesh_protocol.h"
#include <atomic>
#include <cassert>
#include <cstdio>
#include <string>
#include <vector>
namespace esphome::steinel_mesh {
#define ESP_LOGI(...) ((void)0)
#define ESP_LOGE(...) ((void)0)
uint32_t now = 100;
uint32_t millis() { return now; }
namespace network { bool online=true; bool is_connected(){return online;} }
namespace esp32_ble {
struct BLE { bool active=false; bool is_active(){return active;} };
BLE ble, *global_ble=&ble;
}
constexpr int ESP_BLUEDROID_STATUS_ENABLED=2;
int host=0;
int esp_bluedroid_get_status(){return host;}
struct Preference {
  bool value{false}, present{true};
  bool load(bool *target) { *target=value; return present; }
};
struct Sensor { void publish_state(bool) {} };
class SteinelMesh {
 public:
  static constexpr uint16_t FLAG_ENABLED=1,FLAG_REMOVE_PENDING=2,FLAG_DEVICE_CATALOG=8;
  bool has_config{true},update_pending{false},catalog_valid_{true},legacy_profile_{false},
       configured_{true},mesh_mode_enabled_{false},mesh_start_pending_{false};
  std::atomic<bool> actual_output_forced_unavailable_{true};
  struct Config { uint16_t flags{FLAG_DEVICE_CATALOG},onoff_address{2}; } config_;
  Preference import_guard_preference_;
  Sensor ready;
  Sensor *ready_binary_sensor_{&ready};
  protocol::Catalog catalog_{};
  uint16_t identity_node_address_{0};
  unsigned registrations{0},identity_scans{0};
  std::vector<uint32_t> devices;
  std::string status;
  bool load_auto_update_() { return update_pending; }
  bool load_config_() { return has_config; }
  bool can_bootstrap_{false}, staged{false};
  unsigned imports{};
  bool bootstrap_mesh_() { ++imports; if (!staged) return false; has_config=true; return true; }
  bool load_catalog_() { return catalog_valid_; }
  void load_group_() {}
  int schedules_[32]{};
  bool record_(unsigned,int&,bool) { return false; }
  void setup_group_entities_() { assert(catalog_valid_); }
  void load_advertised_identity_() {}
  void load_retired_address_() {}
  void load_address_policy_() {}
  void load_address_confirmation_() {}
  void load_device_key_() {}
  void set_status_(const std::string &message) { status=message; }
  void begin_identity_scan_() { ++identity_scans; }
  void setup_node_entities_() {
    if (!catalog_valid_) return;
    ++registrations;
    for (size_t i=0;i<catalog_.count;++i)
      if (catalog_.nodes[i].selected)
        devices.push_back(protocol::node_identity(catalog_.nodes[i],catalog_.mesh_uuid));
  }
  uint32_t mesh_start_not_before_{}, mesh_start_deadline_{};
  bool identity_scan_started_{};
  std::atomic<bool> identity_scan_pending_{false}, mesh_remove_pending_{false};
  unsigned starts{};
  bool initialize_mesh_(){++starts; return true;}
  void advance_mesh_start_();
  void setup();
};
"""
main = r"""
}
int main() {
  using namespace esphome::steinel_mesh;
  for (unsigned count : {0,1,4,16}) {
    std::vector<uint32_t> reference;
    for (bool update : {false,true}) for (bool enabled : {true,false}) {
      SteinelMesh gateway;
      gateway.update_pending=update;
      gateway.config_.flags |= enabled ? SteinelMesh::FLAG_ENABLED : 0;
      gateway.catalog_.mesh_uuid[0]=1;
      gateway.catalog_.count=16;
      for (size_t i=0;i<16;++i) {
        auto &node=gateway.catalog_.nodes[i];
        node.address=uint16_t(2+i*8);node.selected=i<count;
        node.uuid[0]=uint8_t(i+1);
      }
      gateway.setup();
      assert(gateway.registrations==1 && gateway.devices.size()==count);
      if (!update && enabled) reference=gateway.devices;
      assert(gateway.devices==reference);
      assert(gateway.identity_scans==0 && gateway.imports==0);
      assert(gateway.mesh_start_pending_==(!update && enabled));
      assert(gateway.actual_output_forced_unavailable_==(!enabled || update));
    }
  }
  // Component setup order does not imply the BLE loop has run.
  SteinelMesh delayed;
  delayed.config_.flags |= SteinelMesh::FLAG_ENABLED;
  delayed.setup();
  delayed.advance_mesh_start_();
  assert(delayed.mesh_start_pending_ && !delayed.starts);
  esp32_ble::ble.active=true;
  delayed.advance_mesh_start_();
  assert(delayed.mesh_start_pending_ && !delayed.starts);
  host=ESP_BLUEDROID_STATUS_ENABLED;
  delayed.advance_mesh_start_();
  delayed.advance_mesh_start_();
  assert(delayed.starts==1 && !delayed.mesh_start_pending_);
  // Wi-Fi can associate on either side of the offline startup deadline.
  for (bool early : {true,false}) {
    now=0xfffffff0;
    network::online=false;
    SteinelMesh gateway;
    gateway.config_.flags |= SteinelMesh::FLAG_ENABLED;
    gateway.setup();
    now+=11998;
    gateway.advance_mesh_start_();
    assert(!gateway.starts && gateway.mesh_start_pending_);
    ++now;
    network::online=early;
    gateway.advance_mesh_start_();
    assert(gateway.starts==unsigned(early) && gateway.mesh_start_pending_==!early);
    ++now;
    gateway.advance_mesh_start_();
    assert(gateway.starts==1 && !gateway.mesh_start_pending_);
    for (bool connected : {true,false,true}) {
      ++now;
      network::online=connected;
      gateway.advance_mesh_start_();
      assert(gateway.starts==1 && !gateway.mesh_start_pending_);
    }
  }
  network::online=false;
  for(bool ready : {false,true}) {
    now=0xfffffff0;
    SteinelMesh offline;
    offline.config_.flags |= SteinelMesh::FLAG_ENABLED;
    offline.setup();
    esp32_ble::ble.active=ready;
    now+=11999;
    offline.advance_mesh_start_();
    assert(offline.mesh_start_pending_ && !offline.starts);
    ++now;
    offline.advance_mesh_start_();
    assert(!offline.mesh_start_pending_ && offline.starts==unsigned(ready));
    if(!ready) assert(offline.status.find("Bluetooth unavailable")!=std::string::npos);
  }
  SteinelMesh absent;absent.has_config=false;absent.setup();
  assert(absent.registrations==0 && !absent.mesh_start_pending_);
  assert(absent.imports==0); // tombstone
  for(bool updating : {false,true}) for(bool interrupted : {false,true}) {
    SteinelMesh blank;
    blank.has_config=false;
    blank.update_pending=updating;
    blank.staged=true;
    blank.import_guard_preference_.present=interrupted;
    blank.import_guard_preference_.value=interrupted;
    blank.setup();
    assert(blank.imports==unsigned(!updating) && blank.registrations==unsigned(!updating));
    assert(!blank.mesh_start_pending_ && !blank.can_bootstrap_);
  }
  SteinelMesh invalid;invalid.catalog_valid_=false;invalid.setup();
  assert(invalid.registrations==0 && !invalid.mesh_start_pending_);
  SteinelMesh interrupted;interrupted.import_guard_preference_.value=true;interrupted.setup();
  assert(interrupted.registrations==0 && !interrupted.mesh_start_pending_);
  std::puts("Production startup: selected device IDs survive Mesh disable and firmware update; invalid/absent catalogs remain excluded");
}
"""

with tempfile.TemporaryDirectory(prefix="steinel-disabled-devices-") as temporary:
    binary = str(Path(temporary) / "startup")
    subprocess.run(
        [
            os.environ.get("CXX", "c++"),
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fsanitize=address,undefined",
            "-I",
            str(ROOT / "esphome/components/steinel_mesh"),
            "-x",
            "c++",
            "-",
            "-o",
            binary,
        ],
        input=harness + production + main,
        text=True,
        check=True,
    )
    subprocess.run([binary], check=True)
