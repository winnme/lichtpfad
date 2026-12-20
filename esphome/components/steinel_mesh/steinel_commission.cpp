#include "steinel_mesh.h"
#include "esp_ble_mesh_provisioning_api.h"
#include "esp_ble_mesh_networking_api.h"
#include "esp_random.h"
#include "esphome/core/hal.h"

namespace esphome::steinel_mesh {
namespace {
std::string uuid_text(const std::array<uint8_t,16> &uuid) {
  constexpr char digits[] = "0123456789abcdef";
  std::string text;
  text.reserve(32);
  for (auto byte : uuid) {
    text += digits[byte >> 4];
    text += digits[byte & 15];
  }
  return text;
}
uint16_t binding_flag(uint16_t cid, uint16_t mid) {
  if (cid == 0xFFFF) return protocol::binding_capability(mid);
  if (cid != 0x0563) return 0;
  return mid == 0x1001 ? protocol::VENDOR_LC : mid == 0x1003 ? protocol::VENDOR_SENSOR : 0;
}
}  // namespace

void SteinelMesh::commission_api_(AsyncWebServerRequest *request) {
  std::unique_lock<std::mutex> state(state_mutex_);
  std::unique_lock<std::mutex> lock(commission_mutex_);
  auto reply = [&](int code, std::string_view body = "{}") {
    lock.unlock();
    state.unlock();
    send_json_(request, code, body);
  };
  if (cloud_busy_.load() || reboot_pending_.load() || auto_update_running_.load()) return reply(409);
  const bool post = request->method() == HTTP_POST;
  const std::string action = request->arg("action").c_str();
  const std::string confirm = request->arg("confirm").c_str();
  if (!configured_) {
    bool interrupted = false;
    import_guard_preference_.load(&interrupted);
    StoredConfig previous{};
    if (interrupted || mesh_mode_enabled_ || (config_preference_.load(&previous) && previous.magic == CONFIG_MAGIC))
      return reply(409);
    if (!post) return reply(200, R"({"mode":"empty"})");
    if (action != "create" || confirm != "CREATE_LOCAL_NETWORK") return reply(400);
    std::unique_ptr<protocol::Catalog> catalog(new (std::nothrow) protocol::Catalog{});
    if (!catalog) return reply(503);
    StoredConfig config{};
    config.local_address = 1;
    // Legacy address fields must be nonzero. No legacy requests run in catalog mode.
    config.onoff_address = config.lc_address = config.sensor_address = 0x100;
    config.flags = FLAG_LOCAL | FLAG_ENABLED | FLAG_DEVICE_CATALOG | FLAG_IV_INDEX_CONFIRMED;
    std::strcpy(config.network_name, "Local Mesh");
    esp_fill_random(config.net_key.data(), 16);
    esp_fill_random(config.app_key.data(), 16);
    esp_fill_random(config.mesh_uuid.data(), 16);
    protocol::LocalAllocation allocation{};
    allocation.network = catalog->mesh_uuid = config.mesh_uuid;
    // Publish the configuration last. Without it the new records are inert.
    if (!allocation_preference_.save(&allocation) || !save_catalog_(*catalog) ||
        !config_preference_.save(&config) || !global_preferences->sync()) return reply(503);
    reboot_at_ = millis() + 1500;
    reboot_pending_.store(true);
    return reply(202);
  }
  if (!(config_.flags & FLAG_LOCAL)) return reply(post ? 403 : 200, R"({"mode":"imported"})");
  if (!mesh_ready_.load() || !catalog_valid_) return reply(409);
  if (!commission_) {
    std::unique_ptr<Commission> fresh(new (std::nothrow) Commission{});
    if (!fresh || !allocation_preference_.load(&fresh->allocation) ||
        fresh->allocation.network != config_.mesh_uuid) return reply(503);
    removal_preference_.load(&fresh->removal);
    if (fresh->removal.network != config_.mesh_uuid) fresh->removal = {};
    bool pending = false;
    for (unsigned i = 0; i < catalog_.count; ++i)
      pending |= fresh->removal.address == catalog_.nodes[i].address && fresh->removal.pending == catalog_.nodes[i].uuid;
    if (!pending) fresh->removal = {};
    commission_ = std::move(fresh);
  }
  auto &c = *commission_;
  auto &a = c.allocation;
  if (!post) {
    std::string out = "{\"mode\":\"local\",\"step\":" + std::to_string(c.step) +
        ",\"next\":" + std::to_string(a.next) + ",\"pending\":\"" +
        (a.address ? uuid_text(a.pending) : "") + "\",\"candidates\":[";
    for (auto &entry : c.candidates) {
      if (!entry.seen || millis() - entry.seen > 30000) continue;
      if (out.back() != '[') out += ',';
      out += "{\"uuid\":\"" + uuid_text(entry.uuid) + "\",\"rssi\":" + std::to_string(entry.rssi) + "}";
    }
    return reply(200, out + "],\"removing\":\"" +
        (c.removal.address ? uuid_text(c.removal.pending) : "") + "\"}");
  }
  if (c.step != Commission::IDLE && c.step != Commission::ERROR) return reply(409);
  if (action == "remove-preview" && !a.address) {
    auto arg = request->arg("address");
    uint32_t address{};
    if (!protocol::decimal_u32(arg.data(),arg.size(),1,0x7fff,address)) return reply(400);
    for (unsigned i = 0; i < catalog_.count; ++i) {
      const auto &n = catalog_.nodes[i];
      if (n.address != address) continue;
      if (c.removal.address && c.removal.address != address) return reply(409);
      c.node = n;
      c.proof = esp_random() | 1U;
      c.preview_at = millis();
      return reply(200, "{\"uuid\":\"" + uuid_text(n.uuid) + "\",\"address\":" +
          std::to_string(address) + ",\"id\":" + std::to_string(c.proof) + "}");
    }
    return reply(404);
  }
  if (action == "remove" && !a.address && c.proof && millis()-c.preview_at <= 60000 &&
      confirm == uuid_text(c.node.uuid) && request->arg("id").c_str() == std::to_string(c.proof)) {
    c.proof = c.sent = 0;
    c.step = c.removal.address == c.node.address && c.removal.pending == c.node.uuid
        ? Commission::DELETE_NODE : Commission::RESET_NODE;
    return reply(202);
  }
  c.proof = 0;
  if (c.removal.address) return reply(409);
  if (action == "abandon" && a.address && confirm == uuid_text(a.pending)) {
    if (esp_ble_mesh_provisioner_get_node_with_addr(a.address)) return reply(409);
    auto next = a;
    next.address = 0;
    next.pending.fill(0);
    if (!allocation_preference_.save(&next) || !global_preferences->sync()) return reply(503);
    a = next;
    c.step = Commission::IDLE;
    return reply(200);
  }
  if (action == "resume" && a.address && confirm == uuid_text(a.pending)) {
    for (unsigned i = 0; i < catalog_.count; ++i) {
      const auto &n = catalog_.nodes[i];
      if (n.address != a.address || n.uuid != a.pending) continue;
      auto next = a;
      next.address = 0;
      next.pending.fill(0);
      if (!allocation_preference_.save(&next) || !global_preferences->sync()) return reply(503);
      a = next;
      c.step = Commission::IDLE;
      return reply(200);
    }
    c.step = Commission::PAGE;
    c.sent = 0;
    c.cursor = 0;
    return reply(202);
  }
  if (action != "provision" || a.address || catalog_.count >= protocol::MAX_NODES) return reply(409);
  for (auto &entry : c.candidates) {
    if (!entry.seen || millis() - entry.seen > 30000 || confirm != uuid_text(entry.uuid)) continue;
    auto next = a;
    if (!next.reserve(entry.uuid)) return reply(409);
    for (size_t i = 0; i < catalog_.count; ++i) {
      const auto &node = catalog_.nodes[i];
      if (node.uuid == entry.uuid || node.address + node.element_count > next.address) return reply(409);
    }
    if (!allocation_preference_.save(&next) || !global_preferences->sync()) return reply(503);
    a = next;
    c.step = Commission::LINK;
    c.sent = millis();
    if (esp_ble_mesh_provisioner_prov_device_with_addr(entry.uuid.data(), entry.mac, entry.type,
        ESP_BLE_MESH_PROV_ADV, 0, a.address) != ESP_OK) {
      c.step = Commission::ERROR;
      return reply(503);
    }
    return reply(202);
  }
  reply(400);
}

void SteinelMesh::commission_event_(esp_ble_mesh_prov_cb_event_t event, esp_ble_mesh_prov_cb_param_t *param) {
  if (!(config_.flags & FLAG_LOCAL)) return;
  std::lock_guard<std::mutex> lock(commission_mutex_);
  if (!commission_) return;
  auto &c = *commission_;
  if (event == ESP_BLE_MESH_PROVISIONER_DELETE_NODE_WITH_ADDR_COMP_EVT) {
    const auto &result = param->provisioner_delete_node_with_addr_comp;
    if (c.step == Commission::WAIT_DELETE && result.unicast_addr == c.node.address) {
      c.step = result.err_code ? Commission::ERROR : Commission::FORGET;
      c.sent = 0;
    }
    return;
  }
  if (event == ESP_BLE_MESH_PROVISIONER_RECV_UNPROV_ADV_PKT_EVT) {
    const auto &adv = param->provisioner_recv_unprov_adv_pkt;
    if (adv.bearer != ESP_BLE_MESH_PROV_ADV || adv.oob_info != 0) return;
    auto *slot = &c.candidates[0];
    for (auto &entry : c.candidates) {
      if (!std::memcmp(entry.uuid.data(), adv.dev_uuid, 16)) { slot = &entry; break; }
      if (!entry.seen || entry.seen < slot->seen) slot = &entry;
    }
    std::memcpy(slot->uuid.data(), adv.dev_uuid, 16);
    std::memcpy(slot->mac, adv.addr, sizeof(slot->mac));
    slot->type = adv.addr_type;
    slot->seen = millis();
    slot->rssi = adv.rssi;
  } else {
    const auto &result = param->provisioner_prov_complete;
    if (c.step != Commission::LINK || result.unicast_addr != c.allocation.address ||
        result.netkey_idx != config_.net_key_index ||
        std::memcmp(result.device_uuid, c.allocation.pending.data(), 16)) return;
    c.step = Commission::PAGE;
    c.sent = 0;
  }
}

void SteinelMesh::advance_commission_() {
  std::unique_lock<std::mutex> lock(commission_mutex_, std::try_to_lock);
  if (!lock || !commission_ || reboot_pending_.load()) return;
  auto &c = *commission_;
  auto &a = c.allocation;
  if (c.step == Commission::IDLE || c.step == Commission::ERROR) return;
  // A new HTTP link request can start between the loop tick and this lock.
  const uint32_t now = millis();
  if (c.step == Commission::LINK) {
    if (now - c.sent > 90000) c.step = Commission::ERROR;
    return;
  }
  if (c.step == Commission::WAIT_DELETE) {
    if (now - c.sent > 10000) c.step = Commission::ERROR;
    return;
  }
  if (c.sent) {
    if (access_operation_.load() != AccessOperation::COMMISSION) c.step = Commission::ERROR;
    return;
  }
  if (access_operation_.load() != AccessOperation::NONE) return;
  if (c.step == Commission::JOURNAL) {
    auto record = a;
    record.pending = c.node.uuid;
    record.address = c.node.address;
    if (!removal_preference_.save(&record) || !global_preferences->sync()) {
      c.step = Commission::ERROR;
      return;
    }
    c.removal = record;
    c.step = Commission::DELETE_NODE;
  }
  if (c.step == Commission::DELETE_NODE) {
    const auto *node = esp_ble_mesh_provisioner_get_node_with_addr(c.node.address);
    if (!node) c.step = Commission::FORGET;
    else {
      if (node->unicast_addr != c.node.address || std::memcmp(node->dev_uuid,c.node.uuid.data(),16) ||
          esp_ble_mesh_provisioner_delete_node_with_addr(c.node.address) != 0) {
        c.step = Commission::ERROR;
        return;
      }
      c.step = Commission::WAIT_DELETE;
      c.sent = now;
      return;
    }
  }
  if (c.step == Commission::FORGET) {
    std::unique_ptr<protocol::Catalog> staged(new (std::nothrow) protocol::Catalog(catalog_));
    if (!staged) { c.step = Commission::ERROR; return; }
    unsigned i = 0;
    while (i < staged->count && (staged->nodes[i].address != c.node.address ||
           staged->nodes[i].uuid != c.node.uuid)) ++i;
    if (i == staged->count) { c.step = Commission::ERROR; return; }
    for (; i+1 < staged->count; ++i) staged->nodes[i] = staged->nodes[i+1];
    staged->nodes[--staged->count] = {};
    if (!save_catalog_(*staged)) { c.step = Commission::ERROR; return; }
    reboot_at_ = now + 1500;
    reboot_pending_.store(true);
    return;
  }
  if (c.step == Commission::SAVE) {
    std::unique_ptr<protocol::Catalog> staged(new (std::nothrow) protocol::Catalog(catalog_));
    if (!staged || staged->count >= protocol::MAX_NODES) { c.step = Commission::ERROR; return; }
    staged->nodes[staged->count++] = c.node;
    if (!save_catalog_(*staged)) { c.step = Commission::ERROR; return; }
    a.address = 0;
    a.pending.fill(0);
    if (!allocation_preference_.save(&a) || !global_preferences->sync()) c.step = Commission::ERROR;
    reboot_at_ = now + 1500;
    reboot_pending_.store(true);
    return;
  }
  esp_ble_mesh_client_common_param_t p{};
  esp_ble_mesh_cfg_client_get_state_t get{};
  esp_ble_mesh_cfg_client_set_state_t set{};
  p.model = node_model_(0);
  p.model->keys[0] = ESP_BLE_MESH_KEY_DEV;
  p.ctx.net_idx = config_.net_key_index;
  p.ctx.app_idx = ESP_BLE_MESH_KEY_DEV;
  p.ctx.addr = a.address;
  p.ctx.send_ttl = 7;
  p.msg_timeout = 3500;
  if (c.step == Commission::RESET_NODE) {
    p.ctx.addr = c.node.address;
    const auto *node = esp_ble_mesh_provisioner_get_node_with_addr(p.ctx.addr);
    if (!node || node->unicast_addr != p.ctx.addr || std::memcmp(node->dev_uuid,c.node.uuid.data(),16) ||
        std::memcmp(node->dev_key,c.node.device_key.data(),16)) { c.step = Commission::ERROR; return; }
    p.opcode = ESP_BLE_MESH_MODEL_OP_NODE_RESET;
  } else if (c.step == Commission::PAGE) {
    const auto *node = esp_ble_mesh_provisioner_get_node_with_addr(a.address);
    if (!node || node->unicast_addr != a.address || !node->element_num || node->element_num > protocol::MAX_ELEMENTS ||
        std::memcmp(node->dev_uuid, a.pending.data(), 16)) { c.step = Commission::ERROR; return; }
    c.node = {};
    c.node.address = a.address;
    c.node.uuid = a.pending;
    c.node.element_count = node->element_num;
    std::memcpy(c.node.device_key.data(), node->dev_key, 16);
    std::snprintf(c.node.name, sizeof(c.node.name), "Mesh %04X", a.address);
    p.opcode = ESP_BLE_MESH_MODEL_OP_COMPOSITION_DATA_GET;
  } else if (c.step == Commission::KEY) {
    p.opcode = ESP_BLE_MESH_MODEL_OP_APP_KEY_ADD;
    set.app_key_add.net_idx = config_.net_key_index;
    set.app_key_add.app_idx = config_.app_key_index;
    std::memcpy(set.app_key_add.app_key, config_.app_key.data(), 16);
  } else {
    uint16_t position = 0;
    bool found = false;
    c.page.visit([&](uint8_t index, uint16_t cid, uint16_t model) {
      if (found || !binding_flag(cid, model) || position++ != c.cursor) return;
      c.element = a.address + index;
      c.company = cid;
      c.model = model;
      found = true;
    });
    if (!found) { c.step = Commission::SAVE; return; }
    p.opcode = ESP_BLE_MESH_MODEL_OP_MODEL_APP_BIND;
    set.model_app_bind = {c.element, config_.app_key_index, c.model, c.company};
  }
  if (!begin_access_operation_(AccessOperation::COMMISSION, p.opcode)) return;
  access_deadline_.store(now + p.msg_timeout + 750);
  c.opcode = p.opcode;
  c.sent = now ? now : 1;
  const auto error = c.step == Commission::PAGE ? esp_ble_mesh_config_client_get_state(&p, &get)
                                               : esp_ble_mesh_config_client_set_state(&p, &set);
  if (!record_access_send_result_(AccessOperation::COMMISSION, p.opcode, error)) c.step = Commission::ERROR;
}

void SteinelMesh::commission_reply_(esp_ble_mesh_cfg_client_cb_event_t event,
                                   esp_ble_mesh_cfg_client_cb_param_t *param) {
  std::lock_guard<std::mutex> lock(commission_mutex_);
  if (!commission_ || !param->params) return;
  auto &c = *commission_;
  if (c.step == Commission::RESET_NODE) {
    const auto &p = *param->params;
    if (!c.sent || p.opcode != c.opcode || p.ctx.addr != c.node.address ||
        p.ctx.net_idx != config_.net_key_index || p.ctx.app_idx != ESP_BLE_MESH_KEY_DEV) return;
    const bool ack = event == ESP_BLE_MESH_CFG_CLIENT_SET_STATE_EVT && !param->error_code &&
        p.ctx.recv_op == ESP_BLE_MESH_MODEL_OP_NODE_RESET_STATUS;
    c.step = ack ? Commission::JOURNAL : Commission::ERROR;
    c.sent = 0;
    complete_access_operation_(c.opcode, ack);
    return;
  }
  if (!c.sent || param->params->opcode != c.opcode || param->params->ctx.addr != c.allocation.address) return;
  bool ok = false;
  if (!param->error_code && c.step == Commission::PAGE && event == ESP_BLE_MESH_CFG_CLIENT_GET_STATE_EVT) {
    const auto &status = param->status_cb.comp_data_status;
    const auto *buf = status.composition_data;
    std::array<uint16_t,protocol::MAX_ELEMENTS> caps{};
    uint8_t count{};
    if (status.page == 0 && buf && buf->len <= sizeof(c.page.bytes) &&
        protocol::composition(buf->data,buf->len,caps,count) && count == c.node.element_count) {
      c.page.length = buf->len;
      std::memcpy(c.page.bytes,buf->data,buf->len);
      c.node.company_id = protocol::le16(buf->data);
      c.node.product_id = protocol::le16(buf->data + 2);
      c.node.selected = c.node.company_id == 0x0563;
      c.step = c.node.selected ? Commission::KEY : Commission::SAVE;
      ok = true;
    }
  } else if (!param->error_code && event == ESP_BLE_MESH_CFG_CLIENT_SET_STATE_EVT) {
    if (c.step == Commission::KEY) {
      const auto &v = param->status_cb.appkey_status;
      ok = !v.status && v.net_idx == config_.net_key_index && v.app_idx == config_.app_key_index;
      if (ok) c.step = Commission::BIND;
    } else if (c.step == Commission::BIND) {
      const auto &v = param->status_cb.model_app_status;
      if (v.element_addr != c.element || v.model_id != c.model || v.company_id != c.company ||
          v.app_idx != config_.app_key_index) return;
      ok = !v.status;
      if (ok) {
        auto &element = c.node.elements[c.element - c.node.address];
        element.app_key = v.app_idx;
        element.capabilities |= binding_flag(c.company, c.model);
        ++c.cursor;
      }
    }
  }
  if (!ok) c.step = Commission::ERROR;
  c.sent = 0;
  complete_access_operation_(c.opcode, ok);
}
}  // namespace esphome::steinel_mesh
