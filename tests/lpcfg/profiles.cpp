#include "lpcfg_store.h"
#include "lpcfg_areas.h"
#include <psa/crypto.h>
#include <cassert>
#include <iostream>

using namespace esphome::steinel_mesh;
constexpr int ESP_MAC_WIFI_STA = 0, NVS_READONLY = 0;
int esp_read_mac(uint8_t *out, int) {
  for (int i = 0; i < 6; ++i) out[i] = 17 * i;
  return ESP_OK;
}

// PRODUCTION_AREA_CODE

struct Expected {
  const std::string &bytes;
  size_t offset{};
  bool update(const uint8_t *p, size_t n) {
    if (offset + n > bytes.size() || std::memcmp(p, bytes.data() + offset, n)) return false;
    offset += n;
    return true;
  }
  bool finish() const { return offset == bytes.size(); }
};

void stage(LpcfgStore &store, const std::string &image) {
  assert(store.begin(image.size()));
  for (size_t i = 0; i < image.size(); i += 211)
    assert(store.append(i, reinterpret_cast<const uint8_t *>(image.data() + i),
                        std::min<size_t>(211, image.size() - i)));
  Expected match{image};
  assert(store.validate(match));
}

int main() {
  assert(psa_crypto_init() == PSA_SUCCESS);
  protocol::Catalog catalog;
  Identity app;
  std::cin.read(reinterpret_cast<char *>(catalog.mesh_uuid.data()), 16);
  std::cin.read(reinterpret_cast<char *>(app.data()), 16);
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
  auto read = [] {
    uint32_t length{};
    std::cin.read(reinterpret_cast<char *>(&length), 4);
    assert(length <= LpcfgStore::MAX_BYTES);
    std::string result(length, ' ');
    assert(std::cin.read(result.data(), length));
    return result;
  };
  const auto base = read(), next = read(), payload = read(), old_map = read();
  Sealed sealed{};
  size_t size = payload.size();
  assert(size <= sealed.size());
  std::memcpy(sealed.data(), payload.data(), size);
  LpcfgStore store;
  assert(store.open());
  stage(store, base);
  assert(store.commit());
  const auto previous = std::string(store.area_key());
  Sealed original{};
  size_t old_size = old_map.size();
  assert(old_size <= original.size());
  std::memcpy(original.data(), old_map.data(), old_size);
  assert(access_areas(original, old_size, true, store.area_key()));
  stage(store, next);
  areas::Plan plan;
  auto open = [&](LpcfgStore &s, bool pending) {
    return open_areas(s, app, catalog.mesh_uuid, catalog, sealed, size, plan, pending);
  };
  assert(!open(store, false));
  assert(open(store, true) && plan.profiles.count == 2);
  assert(plan.profiles.find(2)->seconds == 180 && plan.profiles.find(6)->seconds == 120);
  catalog.nodes[1].uuid[0] ^= 1;
  assert(!open(store, true));
  catalog.nodes[1].uuid[0] ^= 1;
  catalog.nodes[0].elements[3].sensor_group = 0xc000;
  assert(!open(store, true));
  catalog.nodes[0].elements[3].sensor_group = 0xc001;
  sealed[size - 1] ^= 1;
  assert(!open(store, true));
  sealed[size - 1] ^= 1;
  assert(open(store, true));
  assert(access_areas(sealed, size, true, store.area_key(true)));
  LpcfgStore interrupted;
  assert(interrupted.open() && previous == interrupted.area_key());
  assert(!open(interrupted, false));
  original.fill(0);
  old_size = original.size();
  assert(access_areas(original, old_size, false, interrupted.area_key()));
  assert(open_areas(interrupted, app, catalog.mesh_uuid, catalog, original, old_size, plan));
  assert(plan.count == 1 && !plan.profiles.count);
  fail_commit = true;
  assert(!access_areas(sealed, size, true, store.area_key(true)));
  fail_commit = false;
  assert(open_areas(interrupted, app, catalog.mesh_uuid, catalog, original, old_size, plan));
  store.discard();
  assert(!open(store, true));
  stage(store, next);
  assert(open(store, true));
  assert(access_areas(sealed, size, true, store.area_key(true)));
  assert(store.commit());
  LpcfgStore reboot;
  assert(reboot.open() && previous != reboot.area_key());
  sealed.fill(0);
  size = sealed.size();
  assert(access_areas(sealed, size, false, reboot.area_key()));
  assert(!open_areas(reboot, app, catalog.mesh_uuid, catalog, original, old_size, plan));
  assert(open(reboot, false) && plan.profiles.revision == 2);
  struct State {
    bool was_available{true}, composition_checked{true}, composition_matches{true};
    protocol::PendingControls controls{};
    uint32_t threshold{2000}, run_time{180000}, stale_after{200000}, value_seen[5]{0,0,0,90,90};
  } state;
  using areas::Match;
  const auto compare = [&](uint32_t now) {
    const auto &p = *plan.profiles.find(2);
    return areas::compare(state, now, p.lux, p.seconds);
  };
  assert(compare(100) == Match::MATCH && compare(180090) == Match::UNKNOWN);
  state.threshold = 900;
  assert(compare(100) == Match::DIFFERENT);
  state.controls.pending = 1;
  assert(compare(100) == Match::UNKNOWN);
  state.controls.pending = 0;
  state.composition_matches = false;
  assert(compare(100) == Match::UNKNOWN);
}
