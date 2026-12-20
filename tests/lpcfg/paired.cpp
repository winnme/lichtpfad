// Host transport for the unmodified configuration handlers. Only the HTTP
// adapter, station MAC, clock, random challenge source and NVS are simulated.
#include "lpcfg_store.h"
#include "lpcfg_changes.h"
#include "lpcfg_areas.h"
#include <psa/crypto.h>
#include <atomic>
#include <cassert>
#include <iostream>
#include <mutex>
#include <optional>

using namespace esphome::steinel_mesh;
constexpr int ESP_MAC_WIFI_STA = 0, NVS_READONLY = 0;
int esp_read_mac(uint8_t *out, int) {
  for (int i = 0; i < 6; ++i) out[i] = i;
  return ESP_OK;
}
uint32_t now = 100;
uint32_t millis() { return now; }
void esp_fill_random(uint8_t *p, size_t n) { std::memset(p, ++now, n); }
int parse_hex(const char *p, size_t len, uint8_t *out, size_t n) {
  if (len != n * 2) return -1;
  for (size_t i = 0; i < n; ++i)
    if (std::sscanf(p + i * 2, "%2hhx", out + i) != 1) return -1;
  return int(len);
}
struct httpd_req_t { std::string uri, result; int status = 200; };
void httpd_resp_set_type(httpd_req_t *, const char *) {}
void httpd_resp_set_hdr(httpd_req_t *, const char *, const char *) {}
int httpd_resp_send_chunk(httpd_req_t *req, const char *p, size_t n) {
  if (n) req->result.append(p, n);
  return ESP_OK;
}
struct AsyncWebServerRequest {
  httpd_req_t raw;
  std::map<std::string,std::string> headers;
  operator httpd_req_t *() { return &raw; }
  std::optional<std::string> get_header(const char *k) {
    if (!headers.count(k)) return {};
    return headers.at(k);
  }
  bool authenticate(const char *, const char *) { return true; }
  void (*disconnect)() = nullptr;
  void onDisconnect(void (*callback)()) { disconnect = callback; }
};
namespace esphome::steinel_mesh {
struct SteinelMesh {
  struct { std::array<uint8_t,16> app_key{}, mesh_uuid{}; int app_key_index{}; } config_;
  std::string web_username_, web_password_;
  bool authorized_(AsyncWebServerRequest *req) const { return req->authenticate(web_username_.c_str(), web_password_.c_str()); }
  std::atomic<bool> reboot_pending_{}, cloud_busy_{}, auto_update_running_{};
  uint32_t reboot_at_{};
  bool configured_{}, catalog_valid_{}, can_bootstrap_{true};
  bool bootstrap_mesh_();
  uint16_t sender{};
  bool persist_bootstrap_(const bootstrap::Plan &plan) {
    sender = plan.sender;
    return plan.catalog.count && protocol::valid_catalog(plan.catalog);
  }
  std::mutex node_mutex_;
  protocol::Catalog catalog_;
  struct State { protocol::PendingControls controls; };
  std::array<State, protocol::MAX_NODES> node_states_{};
  void flush_changes_();
  bool load_areas_(areas::Plan &);
  void config_chunk_(AsyncWebServerRequest *, uint8_t *, size_t, size_t, size_t);
  void config_api_(AsyncWebServerRequest *);
  void send_json_(AsyncWebServerRequest *req, int status, const std::string &text) {
    req->raw.result = text;
    req->raw.status = status;
  }
};
}

// PRODUCTION_HANDLERS

int main() {
  assert(psa_crypto_init() == PSA_SUCCESS);
  SteinelMesh gateway;
  auto &record = flash["pair_v1"];
  record.resize(42);
  assert(std::cin.read(reinterpret_cast<char *>(record.data()), record.size()));
  std::string action;
  while (std::getline(std::cin, action)) {
    AsyncWebServerRequest req;
    req.raw.uri = "/api/v2/config/" + action;
    std::string length;
    for (auto k : {"X-LP-SHA256", "X-LP-Proof"}) assert(std::getline(std::cin, req.headers[k]));
    assert(std::getline(std::cin, length));
    size_t size = std::stoul(length);
    assert(size <= LpcfgStore::MAX_BYTES);
    for (size_t offset = 0; offset < size; offset += 157) {
      uint8_t part[157];
      size_t n = std::min(sizeof(part), size-offset);
      assert(std::cin.read(reinterpret_cast<char *>(part), n));
      gateway.config_chunk_(&req, part, n, offset, size);
    }
    if (action == "boot") {
      req.raw.result = std::to_string(gateway.bootstrap_mesh_() ? gateway.sender : 0);
    } else gateway.config_api_(&req);
    if (req.disconnect) req.disconnect();
    if (gateway.reboot_pending_) {
      assert(action == "restart" && req.raw.status == 200 && gateway.reboot_at_ == now + 2000);
      gateway.reboot_pending_ = false;  // Probe replay protection before simulated boot.
    }
    assert(!gateway.configured_ && !gateway.catalog_valid_);
    std::cout << req.raw.status << " " << req.raw.result.size() << "\n" << req.raw.result << std::flush;
  }
}
