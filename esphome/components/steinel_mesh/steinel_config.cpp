#include "steinel_mesh.h"
#include "lpcfg_store.h"
#include "lpcfg_changes.h"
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
  bool issued{}, staged_setup{}, restart_allowed{};
  AsyncWebServerRequest *upload{};
  AsyncWebServerRequest *area_request{};
  std::unique_ptr<std::array<uint8_t, areas::MAX_SEALED>> sealed;
  size_t area_size{}, area_received{};

  void reset() {
    store.discard();
    upload = nullptr;
    area_request = nullptr;
    sealed.reset();
    pending = 0;
    issued = staged_setup = restart_allowed = false;
  }
  void expire() {
    if (issued && uint32_t(millis() - started) >= 300000) reset();
  }
  void issue() {
    restart_allowed = false;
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
using Sealed = std::array<uint8_t, areas::MAX_SEALED>;

bool open_areas(LpcfgStore &store, const Identity &app, const Identity &network,
                const protocol::Catalog &catalog, const Sealed &sealed, size_t length,
                areas::Plan &plan, bool pending = false, bootstrap::Plan *initial = nullptr) {
  if (length <= 44 || length > sealed.size() || (!initial && network != catalog.mesh_uuid)) return false;
  uint8_t device[6];
  Digest digest{}, key{};
  size_t size{};
  psa_hash_operation_t hash = PSA_HASH_OPERATION_INIT;
  if (esp_read_mac(device, ESP_MAC_WIFI_STA) != ESP_OK ||
      psa_hash_setup(&hash, PSA_ALG_SHA_256) != PSA_SUCCESS) return false;
  uint8_t header[32]{};
  const bool hashed = store.export_to([&](const uint8_t *p, size_t n, size_t offset) {
    if (!offset) {
      if (n < sizeof(header) || std::memcmp(p + 8, network.data(), 16)) return false;
      std::memcpy(header, p, sizeof(header));
    }
    return psa_hash_update(&hash, p, n) == PSA_SUCCESS;
  }, pending) && psa_hash_finish(&hash, digest.data(), digest.size(), &size) == PSA_SUCCESS;
  psa_hash_abort(&hash);
  if (!hashed || size != digest.size()) return false;
  auto context = "LPA1/" + hex_bytes(device, 6) + "/" + hex_bytes(network.data(), 16) +
                 "/" + hex_bytes(digest.data(), digest.size());
  if (!mac(app.data(), app.size(), context, key, false)) return false;
  psa_key_attributes_t attr = PSA_KEY_ATTRIBUTES_INIT;
  psa_set_key_type(&attr, PSA_KEY_TYPE_AES);
  psa_set_key_usage_flags(&attr, PSA_KEY_USAGE_DECRYPT);
  psa_set_key_algorithm(&attr, PSA_ALG_GCM);
  psa_key_id_t id{};
  auto rc = psa_import_key(&attr, key.data(), key.size(), &id);
  psa_reset_key_attributes(&attr);
  if (rc != PSA_SUCCESS) return false;
  std::unique_ptr<uint8_t[]> plain(new (std::nothrow) uint8_t[areas::MAX_PLAIN]);
  const auto *p = sealed.data();
  const bool ok = plain &&
      psa_aead_decrypt(id, PSA_ALG_GCM, p + 16, 12, p, 16, p + 28, length - 28,
                       plain.get(), areas::MAX_PLAIN, &size) == PSA_SUCCESS;
  psa_destroy_key(id);
  if (!ok) return false;
  if (initial) return bootstrap::decode(plain.get(), size, network, *initial);
  if (pending || (size >= 4 && !std::memcmp(plain.get(), "LPA2", 4)))
    return areas::decode_profiles(plain.get(), size, header, catalog, plan);
  return areas::decode(plain.get(), size, catalog, plan);
}

bool access_areas(Sealed &sealed, size_t &n, bool write, const char *key = "areas") {
  nvs_handle_t handle;
  if (nvs_open("lpcfg_v1", write ? NVS_READWRITE : NVS_READONLY, &handle) != ESP_OK) return false;
  bool ok = true;
  if (write) {
    ok = nvs_set_blob(handle, key, sealed.data(), n) == ESP_OK && nvs_commit(handle) == ESP_OK;
    std::unique_ptr<Sealed> check(new (std::nothrow) Sealed{});
    size_t read = sealed.size();
    ok = ok && check && nvs_get_blob(handle, key, check->data(), &read) == ESP_OK &&
         read == n && !std::memcmp(check->data(), sealed.data(), n);
  } else {
    ok = nvs_get_blob(handle, key, sealed.data(), &n) == ESP_OK;
  }
  nvs_close(handle);
  return ok;
}
}  // namespace

bool SteinelMesh::bootstrap_mesh_() {
  // Called before starting Bluetooth. Only a paired, unconfigured board
  // can consume a committed setup. A cleared gateway keeps its tombstone.
  if (!can_bootstrap_) return false;
  std::unique_ptr<LpcfgStore> store(new (std::nothrow) LpcfgStore{});
  LpcfgStore::Binding binding;
  uint8_t device[6];
  if (!store || !store->open() || !store->size() || esp_read_mac(device, ESP_MAC_WIFI_STA) != ESP_OK ||
      !store->binding(device, false, {}, {}, binding) || !binding.paired) return false;
  std::unique_ptr<Sealed> data(new (std::nothrow) Sealed{});
  std::unique_ptr<bootstrap::Plan> initial(new (std::nothrow) bootstrap::Plan{});
  std::unique_ptr<areas::Plan> unused(new (std::nothrow) areas::Plan{});
  size_t n = areas::MAX_SEALED;
  if (!data || !initial || !unused || !access_areas(*data, n, false, store->area_key()) ||
      !open_areas(*store, binding.key, binding.network, catalog_, *data, n, *unused, false, initial.get()))
    return false;
  return persist_bootstrap_(*initial);
}

bool SteinelMesh::load_areas_(areas::Plan &plan) {
  std::unique_ptr<Sealed> data(new (std::nothrow) Sealed{});
  size_t n = areas::MAX_SEALED;
  std::unique_ptr<LpcfgStore> store(new (std::nothrow) LpcfgStore{});
  LpcfgStore::Binding binding;
  uint8_t device[6];
  if (!data || !store || !store->open() || esp_read_mac(device, ESP_MAC_WIFI_STA) != ESP_OK ||
      !store->binding(device, configured_, config_.mesh_uuid, config_.app_key, binding)) return false;
  if (access_areas(*data, n, false, store->area_key()) &&
      open_areas(*store, binding.key, binding.network, catalog_, *data, n, plan)) return true;
  n = areas::MAX_SEALED;
  return access_areas(*data, n, false) &&
         open_areas(*store, binding.key, binding.network, catalog_, *data, n, plan);
}

void SteinelMesh::config_chunk_(AsyncWebServerRequest *req, uint8_t *data, size_t len,
                                size_t index, size_t total) {
  auto &t = transfer();
  if (std::string_view(static_cast<httpd_req_t *>(*req)->uri) == "/api/v2/config/areas") {
    if (!index) {
      t.expire();
      if (!req->authenticate(web_username_.c_str(), web_password_.c_str()) || !t.issued ||
          (t.store.phase() != Phase::VALIDATED && (t.store.phase() != Phase::IDLE || !t.store.size())) ||
          total <= 44 || total > areas::MAX_SEALED)
        return;
      t.sealed.reset(new (std::nothrow) Sealed{});
      if (!t.sealed) return;
      t.area_request = req;
      t.area_size = total;
      t.area_received = 0;
      req->onDisconnect([] { if (transfer().area_request) transfer().reset(); });
    }
    if (t.area_request == req) {
      if (index != t.area_received || total != t.area_size || len > total - index) return t.reset();
      std::memcpy(t.sealed->data() + index, data, len);
      t.area_received += len;
    }
    return;
  }
  if (index == 0) {
    t.expire();
    LpcfgStore::Binding binding;
    uint8_t device[6];
    if (std::string_view(static_cast<httpd_req_t *>(*req)->uri) != "/api/v2/config/import" ||
        !req->authenticate(web_username_.c_str(), web_password_.c_str()) ||
        t.store.phase() != Phase::IDLE || !t.issued || t.restart_allowed || esp_read_mac(device, ESP_MAC_WIFI_STA) != ESP_OK ||
        !t.store.binding(device, configured_, config_.mesh_uuid, config_.app_key, binding) ||
        !read_digest(req, "X-LP-SHA256", t.expected) ||
        !t.authorize(req, binding.key, binding.network, "import") || !t.store.begin(total)) return;
    t.upload = req;
    req->onDisconnect([] {
      auto &tx = transfer();
      if (tx.upload) tx.reset();
    });
  }
  if (t.upload == req && !t.store.append(index, data, len)) t.reset();
}

namespace {
std::mutex changes_mutex;
bool changes_error{};

bool access_changes(ConfigChanges &log, const Identity &mesh, const ConfigChanges::Change *change) {
  nvs_handle_t handle{};
  if (nvs_open("lpcfg_v1", NVS_READWRITE, &handle) != ESP_OK) return false;
  const bool ok = log.load(handle, mesh) && (!change || log.append(handle, *change));
  nvs_close(handle);
  return ok;
}
}  // namespace

void SteinelMesh::flush_changes_() {
  // Only the loop task sets and clears changed. Never hold the Bluetooth
  // state lock across a flash operation.
  for (size_t i = 0; i < catalog_.count; ++i) {
    auto &controls = node_states_[i].controls;
    if (!controls.changed) continue;
    for (uint8_t field : {3, 4}) {
      if (!(controls.changed & (1U << field))) continue;
      ConfigChanges::Change change;
      {
        // HTTP inventory copies the entire node state under this lock.
        std::lock_guard<std::mutex> lock(node_mutex_);
        const auto &node = catalog_.nodes[i];
        change = {node.uuid, controls.previous[field - 3], controls.readback[field - 3], node.address, field};
        controls.previous[field - 3] = change.actual;
        controls.changed &= ~(1U << field);
      }
      std::lock_guard<std::mutex> guard(changes_mutex);
      ConfigChanges log;
      if (!access_changes(log, config_.mesh_uuid, &change)) changes_error = true;
    }
  }
}

void SteinelMesh::config_api_(AsyncWebServerRequest *req) {
  auto &t = transfer();
  auto &store = t.store;
  auto *raw = static_cast<httpd_req_t *>(*req);
  const std::string_view uri(raw->uri);
  const auto path = uri.substr(0, uri.find('?'));
  auto reject = [&]() { send_json_(req, 409, R"({"error":"configuration_conflict"})"); };
  if (reboot_pending_.load() || cloud_busy_.load() || auto_update_running_.load())
    return reject();
  if (!store.ready() && !store.open()) return send_json_(req, 503, R"({"error":"storage"})");
  t.expire();
  LpcfgStore::Binding binding;
  uint8_t device[6];
  if (esp_read_mac(device, ESP_MAC_WIFI_STA) != ESP_OK ||
      !store.binding(device, configured_, config_.mesh_uuid, config_.app_key, binding) ||
      (!configured_ && path == "/api/v2/config/changes")) return reject();
  if (path == "/api/v2/config/restart") {
    if (configured_ || !binding.paired || !t.restart_allowed || store.phase() != Phase::IDLE ||
        !t.authorize(req, binding.key, binding.network, "restart")) return reject();
    t.reset();
    reboot_at_ = millis() + 2000;
    reboot_pending_.store(true);
    return send_json_(req, 200, R"({"restarting":true})");
  }
  if (path == "/api/v2/config/import") {
    if (t.upload != req || store.phase() != Phase::COMPLETE) return reject();
    t.upload = nullptr;
    return send_json_(req, 200, R"({"received":true})");
  }
  if (store.size()) {
    uint8_t header[32];
    if (!store.header(header) || std::memcmp(header + 8, binding.network.data(), 16)) return reject();
    std::memcpy(&t.revision, header + 24, 8);
  }
  if (path == "/api/v2/config/areas") {
    std::unique_ptr<areas::Plan> plan(new (std::nothrow) areas::Plan{});
    const bool pending = store.phase() == Phase::VALIDATED;
    bool ok = plan && t.area_request == req && t.area_received == t.area_size && t.issued &&
              !std::memcmp(t.sealed->data(), t.challenge.data(), t.challenge.size());
    uint16_t sender = 0;
    if (ok && !configured_) {
      std::unique_ptr<bootstrap::Plan> initial(new (std::nothrow) bootstrap::Plan{});
      ok = pending && binding.paired && initial && can_bootstrap_ &&
           open_areas(store, binding.key, binding.network, catalog_, *t.sealed, t.area_size,
                      *plan, true, initial.get()) &&
           access_areas(*t.sealed, t.area_size, true, store.area_key(true));
      if (ok) {
        sender = initial->sender;
        t.staged_setup = true;
      }
    } else if (ok) {
      std::lock_guard<std::mutex> lock(node_mutex_);
      ok = catalog_valid_ && open_areas(store, binding.key, binding.network, catalog_,
                                        *t.sealed, t.area_size, *plan, pending) &&
           access_areas(*t.sealed, t.area_size, true, store.area_key(pending));
    }
    if (t.area_request == req) {
      t.area_request = nullptr;
      t.sealed.reset();
      if (!pending) t.reset();
    }
    if (!ok) return reject();
    if (sender)
      return send_json_(req, 200, "{\"pending\":" + std::to_string(t.pending) +
                        ",\"sender\":" + std::to_string(sender) + "}");
    if (pending)
      return send_json_(req, 200, "{\"pending\":" + std::to_string(t.pending) +
                        ",\"profiles\":" + std::to_string(plan->profiles.count) + "}");
    return send_json_(req, 200, "{\"savedAreas\":" + std::to_string(plan->count) +
                      ",\"restartRequired\":true,\"revision\":" + std::to_string(t.revision) +
                      ",\"bytes\":" + std::to_string(store.size()) + "}");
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
    Verify verify{t, binding.network};
    if (!store.validate(verify)) { t.reset(); return reject(); }
  }
  if (path == "/api/v2/config/commit" || path == "/api/v2/config/discard") {
    bool commit = path == "/api/v2/config/commit";
    if (!t.authorize(req, binding.key, binding.network, commit ? "commit" : "discard"))
      return reject();
    if (commit) {
      if (!store.commit()) return reject();
      t.revision = t.pending;
    }
    // Retain only the committed setup's challenge and digest for the
    // separate restart proof. A fresh preview or the original timeout revokes it.
    const bool allow_restart = commit && t.staged_setup;
    t.reset();
    if (allow_restart) t.issued = t.restart_allowed = true;
  }
  if (path == "/api/v2/config/info" && store.phase() == Phase::IDLE) t.issue();
  std::string result = std::string("{\"pairing\":") + (binding.paired ? "1" : "0") +
      (configured_ ? ",\"profileFormat\":1,\"areaFormat\":1" : ",\"archiveOnly\":true") +
      ",\"format\":1,\"archive\":true,\"meshActivation\":false,\"revision\":" +
      std::to_string(t.revision) + ",\"bytes\":" + std::to_string(store.size()) +
      ",\"capacity\":" + std::to_string(store.capacity()) + ",\"appIndex\":" +
      std::to_string(config_.app_key_index) + ",\"network\":\"" + hex_bytes(binding.network.data(), 16) +
      "\",\"device\":\"" + hex_bytes(device, 6) + "\",\"phase\":" + std::to_string(unsigned(store.phase())) +
      ",\"received\":" + std::to_string(store.received()) + ",\"pending\":" + std::to_string(t.pending);
  if (t.issued) result += ",\"challenge\":\"" + hex_bytes(t.challenge.data(), 16) + "\"";
  if (!configured_ && binding.paired && can_bootstrap_) result += ",\"bootstrapFormat\":1,\"setupRestart\":true";
  if (path == "/api/v2/config/changes") {
    std::unique_ptr<ConfigChanges> log(new (std::nothrow) ConfigChanges{});
    {
      std::lock_guard<std::mutex> guard(changes_mutex);
      if (!log || changes_error || !access_changes(*log, config_.mesh_uuid, nullptr))
        return send_json_(req, 503, R"({"error":"journal"})");
    }
    const uint32_t start = log->sequence > log->LIMIT ? log->sequence - log->LIMIT : 0;
    result += ",\"journalSupported\":true,\"sequence\":" + std::to_string(log->sequence) + ",\"changes\":[";
    for (uint32_t i = start; i < log->sequence; ++i) {
      const auto &c = log->events[i % log->LIMIT];
      if (i != start) result += ",";
      result += "{\"sequence\":" + std::to_string(i + 1) + ",\"address\":" + std::to_string(c.address) +
                ",\"uuid\":\"" + hex_bytes(c.uuid.data(), 16) + "\",\"field\":\"" +
                (c.field == 3 ? "threshold" : "run_time") + "\",\"before\":" + std::to_string(c.before) +
                ",\"actual\":" + std::to_string(c.actual) + "}";
    }
    result += "]";
  }
  result += "}";
  httpd_resp_set_hdr(raw, "Cache-Control", "no-store");
  send_json_(req, 200, result);
}
}  // namespace esphome::steinel_mesh
