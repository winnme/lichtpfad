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

int main() {
  assert(psa_crypto_init() == PSA_SUCCESS);
  protocol::Catalog catalog;
  catalog.mesh_uuid.fill(1);
  Identity app;
  app.fill(3);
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
  uint32_t length{};
  std::cin.read(reinterpret_cast<char *>(&length), 4);
  std::string blob(length, ' ');
  std::cin.read(blob.data(), length);
  LpcfgStore store;
  assert(store.open() && store.begin(length));
  assert(store.append(0, reinterpret_cast<const uint8_t *>(blob.data()), length));
  struct Match {
    const std::string &bytes;
    size_t pos{};
    bool update(const uint8_t *p, size_t n) {
      if (pos + n > bytes.size() || std::memcmp(p, bytes.data() + pos, n)) return false;
      pos += n;
      return true;
    }
    bool finish() { return pos == bytes.size(); }
  } match{blob};
  assert(store.validate(match) && store.commit());
  Sealed sealed{};
  std::cin.read(reinterpret_cast<char *>(sealed.data()), sealed.size());
  size_t size = std::cin.gcount();
  areas::Plan plan;
  auto open = [&] { return open_areas(store, app, catalog.mesh_uuid, catalog, sealed, size, plan); };
  assert(open() && plan.count == 1 && plan.entries[0].lux_node == 0);
  assert(access_areas(sealed, size, true));
  sealed.fill(0);
  size = sealed.size();
  assert(access_areas(sealed, size, false) && open());
  for (size_t pos = 0; pos < size; ++pos) {
    sealed[pos] ^= 1;
    assert(!open());
    sealed[pos] ^= 1;
  }
  assert(open());
  flash.at("b0000")[48] ^= 1;
  assert(!open());
}
