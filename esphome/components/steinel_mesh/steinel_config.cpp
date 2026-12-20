#include "steinel_mesh.h"
#include "lpcfg_store.h"
#include "esp_mac.h"
#include "esp_random.h"
#include "psa/crypto.h"

namespace esphome::steinel_mesh {
namespace {
using Digest = std::array<uint8_t, 32>;
using Identity = std::array<uint8_t, 16>;
using Phase = LpcfgStore::Phase;

std::string hex_bytes(const uint8_t *data, size_t size) {
  std::string text;
  text.reserve(size * 2);
  while (size--) {
    text += "0123456789abcdef"[*data >> 4];
    text += "0123456789abcdef"[*data++ & 15];
  }
  return text;
}

bool read_digest(AsyncWebServerRequest *req, const char *name, Digest &bytes) {
  const auto value = req->get_header(name);
  if (!value || value->size() != 64) return false;
  return parse_hex(value->c_str(), 64, bytes.data(), bytes.size()) == 64;
}

bool mac(const uint8_t *key, size_t length, const std::string &message, Digest &result, bool verify) {
  psa_key_attributes_t attr = PSA_KEY_ATTRIBUTES_INIT;
  constexpr auto alg = PSA_ALG_HMAC(PSA_ALG_SHA_256);
  psa_set_key_type(&attr, PSA_KEY_TYPE_HMAC);
  psa_set_key_usage_flags(&attr, verify ? PSA_KEY_USAGE_VERIFY_MESSAGE : PSA_KEY_USAGE_SIGN_MESSAGE);
  psa_set_key_algorithm(&attr, alg);
  psa_key_id_t id{};
  auto rc = psa_import_key(&attr, key, length, &id);
  psa_reset_key_attributes(&attr);
  if (rc != PSA_SUCCESS) return false;
  const auto *input = reinterpret_cast<const uint8_t *>(message.data());
  size_t n = 0;
  if (verify)
    rc = psa_mac_verify(id, alg, input, message.size(), result.data(), result.size());
  else
    rc = psa_mac_compute(id, alg, input, message.size(), result.data(), result.size(), &n);
  psa_destroy_key(id);
  return rc == PSA_SUCCESS && (verify || n == result.size());
}

// All calls run on the single IDF HTTP task. The manager authenticates the
// portable GCM envelope. Only a digest and separate scoped proofs reach HTTP.
struct Transfer {
  LpcfgStore store;
  Identity challenge{};
  Digest expected{};
  uint64_t revision{}, pending{};
  uint32_t started{};
  bool issued{};
  AsyncWebServerRequest *upload{};

  void reset() {
    store.discard();
    upload = nullptr;
    pending = 0;
    issued = false;
  }
  void expire() {
    if (issued && uint32_t(millis() - started) >= 300000) reset();
  }
  void issue() {
    esp_fill_random(challenge.data(), challenge.size());
    started = millis();
    issued = true;
  }
  bool authorize(AsyncWebServerRequest *req, const Identity &app, const Identity &network,
                 const char *verb) const {
    Digest proof{}, derived{};
    uint8_t device[6];
    if (!issued || !read_digest(req, "X-LP-Proof", proof) ||
        esp_read_mac(device, ESP_MAC_WIFI_STA) != ESP_OK) return false;
    auto context = "LPCF-pair-v1/" + hex_bytes(device, 6) + "/" + hex_bytes(network.data(), 16);
    if (!mac(app.data(), app.size(), context, derived, false)) return false;
    const auto msg = std::string(verb) + "/" + hex_bytes(challenge.data(), 16) + "/" +
                     hex_bytes(expected.data(), 32);
    return mac(derived.data(), derived.size(), msg, proof, true);
  }
};

Transfer &transfer() {
  static Transfer state;
  return state;
}

struct Verify {
  Transfer &state;
  const Identity &network;
  psa_hash_operation_t hash = PSA_HASH_OPERATION_INIT;
  bool first{true};
  ~Verify() { psa_hash_abort(&hash); }
  bool update(const uint8_t *data, size_t n) {
    if (first) {
      first = false;
      if (n < 60 || std::memcmp(data + 8, network.data(), 16)) return false;
      std::memcpy(&state.pending, data + 24, 8);
      if (state.pending <= state.revision || psa_hash_setup(&hash, PSA_ALG_SHA_256) != PSA_SUCCESS)
        return false;
    }
    return psa_hash_update(&hash, data, n) == PSA_SUCCESS;
  }
  bool finish() { return psa_hash_verify(&hash, state.expected.data(), 32) == PSA_SUCCESS; }
};
}  // namespace

void SteinelMesh::config_chunk_(AsyncWebServerRequest *req, uint8_t *data, size_t len,
                                size_t index, size_t total) {
  auto &t = transfer();
  if (index == 0) {
    t.expire();
    if (std::string_view(static_cast<httpd_req_t *>(*req)->uri) != "/api/v2/config/import" ||
        !req->authenticate(web_username_.c_str(), web_password_.c_str()) ||
        !configured_ || t.store.phase() != Phase::IDLE || !t.issued ||
        !read_digest(req, "X-LP-SHA256", t.expected) ||
        !t.authorize(req, config_.app_key, config_.mesh_uuid, "import") || !t.store.begin(total)) return;
    t.upload = req;
    req->onDisconnect([] {
      auto &tx = transfer();
      if (tx.upload) tx.reset();
    });
  }
  if (t.upload == req && !t.store.append(index, data, len)) t.reset();
}

void SteinelMesh::config_api_(AsyncWebServerRequest *req) {
  auto &t = transfer();
  auto &store = t.store;
  auto *raw = static_cast<httpd_req_t *>(*req);
  const std::string_view uri(raw->uri);
  const auto path = uri.substr(0, uri.find('?'));
  auto reject = [&]() { send_json_(req, 409, R"({"error":"configuration_conflict"})"); };
  if (!configured_ || reboot_pending_.load() || cloud_busy_.load() || auto_update_running_.load())
    return reject();
  if (!store.ready() && !store.open()) return send_json_(req, 503, R"({"error":"storage"})");
  t.expire();
  if (path == "/api/v2/config/import") {
    if (t.upload != req || store.phase() != Phase::COMPLETE) return reject();
    t.upload = nullptr;
    return send_json_(req, 200, R"({"received":true})");
  }
  if (store.size()) {
    uint8_t header[32];
    if (!store.header(header) || std::memcmp(header + 8, config_.mesh_uuid.data(), 16)) return reject();
    std::memcpy(&t.revision, header + 24, 8);
  }
  if (path == "/api/v2/config/export") {
    if (!store.size()) return send_json_(req, 404, R"({"error":"empty"})");
    httpd_resp_set_type(raw, "application/octet-stream");
    httpd_resp_set_hdr(raw, "Cache-Control", "no-store");
    httpd_resp_set_hdr(raw, "Content-Disposition", "attachment; filename=lichtpfad.lpcfg");
    if (store.export_to([&](const uint8_t *bytes, size_t n, size_t) {
      return httpd_resp_send_chunk(raw, reinterpret_cast<const char *>(bytes), n) == ESP_OK;
    })) httpd_resp_send_chunk(raw, nullptr, 0);
    return;
  }
  if (path == "/api/v2/config/validate") {
    if (store.phase() != Phase::COMPLETE) return reject();
    Verify verify{t, config_.mesh_uuid};
    if (!store.validate(verify)) { t.reset(); return reject(); }
  }
  if (path == "/api/v2/config/commit" || path == "/api/v2/config/discard") {
    bool commit = path == "/api/v2/config/commit";
    if (!t.authorize(req, config_.app_key, config_.mesh_uuid, commit ? "commit" : "discard"))
      return reject();
    if (commit) {
      if (!store.commit()) return reject();
      t.revision = t.pending;
    }
    t.reset();
  }
  if (path == "/api/v2/config/info" && store.phase() == Phase::IDLE) t.issue();
  uint8_t device[6];
  if (esp_read_mac(device, ESP_MAC_WIFI_STA) != ESP_OK) return reject();
  std::string result = "{\"format\":1,\"archive\":true,\"meshActivation\":false,\"revision\":" +
      std::to_string(t.revision) + ",\"bytes\":" + std::to_string(store.size()) +
      ",\"capacity\":" + std::to_string(store.capacity()) + ",\"appIndex\":" +
      std::to_string(config_.app_key_index) + ",\"network\":\"" + hex_bytes(config_.mesh_uuid.data(), 16) +
      "\",\"device\":\"" + hex_bytes(device, 6) + "\",\"phase\":" + std::to_string(unsigned(store.phase())) +
      ",\"received\":" + std::to_string(store.received()) + ",\"pending\":" + std::to_string(t.pending);
  if (t.issued) result += ",\"challenge\":\"" + hex_bytes(t.challenge.data(), 16) + "\"";
  if (path == "/api/v2/config/changes") result += ",\"journalSupported\":false";
  result += "}";
  httpd_resp_set_hdr(raw, "Cache-Control", "no-store");
  send_json_(req, 200, result);
}
}  // namespace esphome::steinel_mesh
