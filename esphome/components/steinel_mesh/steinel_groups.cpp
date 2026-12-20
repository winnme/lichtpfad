#include "esp_random.h"
#include "esphome/core/application.h"
#include "nvs.h"
#include "steinel_mesh.h"
#include "status_json.h"
#include "editor_store.h"

namespace esphome::steinel_mesh {
using namespace groups;
namespace {
int element(const protocol::Node& n, const Member& m, Step step) {
  if (step >= TIME_BIND && step <= VENDOR_SENSOR_BIND) {
    constexpr uint16_t caps[]{protocol::TIME_SERVER, protocol::TIME_SETUP, protocol::SCHEDULER,
                              protocol::SCHEDULER_SETUP, protocol::LC_SETUP, protocol::VENDOR_LC,
                              protocol::VENDOR_SENSOR};
    if (m.identity)
      for (int i = 0; i < n.element_count; ++i)
        if (m.caps[i] & caps[step - TIME_BIND]) return i;
    return -1;
  }
  switch (step) {
    case IDENTITY:
      return 0;
    case PUB:
      return m.sensor == 255 ? -1 : m.sensor;
    case ON_SUB:
    case OUTPUT:
      return protocol::output_element(n);
    case LEVEL:
    case DIM_SUB:
      return protocol::element_with(n, protocol::LIGHTNESS);
    case SETUP:
    case SCENE_SUB:
    case REGISTER:
    case SCENE:
      return protocol::element_with(n, protocol::SCENE);
    default:
      return protocol::element_with(n, protocol::LC);
  }
}
uint16_t model(Step s) {
  if (s >= TIME_BIND && s <= VENDOR_SENSOR_BIND) {
    constexpr uint16_t ids[]{0x1200, 0x1201, 0x1206, 0x1207, 0x1310, 0x1001, 0x1003};
    return ids[s - TIME_BIND];
  }
  switch (s) {
    case PUB:
      return 0x1100;
    case LC_SUB:
      return 0x130f;
    case DIM_SUB:
      return 0x1300;
    case SCENE_SUB:
      return 0x1203;
    case SETUP:
      return 0x1204;
    default:
      return 0x1000;
  }
}
constexpr uint32_t GROUP_KEY = 0x47220000, SCENE_KEY = 0x53220000;
bool fresh(const Job& j) { return !j.busy() && j.finished && millis() - j.finished < 300000; }
uint8_t role(Step s) { return s == PUB ? 1 : s == LC_SUB ? 2 : s == SCENE_SUB ? 8 : 4; }
}  // namespace

template <class T>
bool SteinelMesh::record_(uint32_t key, T& value, bool save) {
  struct Record {
    Identity id;
    T data;
  };
  record_error_ = 0;
  nvs_handle_t handle;
  auto opened = nvs_open("mesh_editor", save ? NVS_READWRITE : NVS_READONLY, &handle);
  if (opened != ESP_OK) {
    if (opened != ESP_ERR_NVS_NOT_FOUND) record_error_ = 503;
    return false;
  }
  std::unique_ptr<EditorStore> store(new (std::nothrow) EditorStore(handle, catalog_, config_.app_key_index));
  if (!store) {
    record_error_ = 503;
    nvs_close(handle);
    return false;
  }
  static_assert(sizeof(T) <= sizeof(store->block.data) && sizeof(Record) <= sizeof(store->scratch));
  static_assert(offsetof(Record, data) == offsetof(EditorStore::Legacy, data));
  auto& current = store->current;
  struct View { Identity& id; T data; } rec{store->stored, {}};
  if constexpr (std::is_same_v<T, Backup>) {
    bool found = store->recovery(key, value, save);
    if (store->damaged) { record_error_ = 507; return false; }
    if (found || save) return found;
    bool ok = store->legacy(key, true, &value, sizeof(value), sizeof(Record));
    if (store->damaged) record_error_ = 507;
    return ok;
  } else {
    int status = store->lookup(key);
    if (status < 0) { record_error_ = 507; return false; }
    if (save) return store->save(key, 0, 1, 0, &value, sizeof(value));
    if (status) memcpy(&rec.data, store->block.data, sizeof(T));
    // Legacy records remain readable until the first verified explicit write.
    else if (!store->legacy(key, false, &rec.data, sizeof(T), sizeof(Record))) return false;
  }
  if (!(rec.id == current)) {
    if (rec.id.version != current.version || rec.id.network != current.network || rec.id.app != current.app)
      return false;
    if constexpr (std::is_same_v<T, Group>) {
      Group next = rec.data;
      memset(next.roles, 0, sizeof(next.roles));
      for (int i = 0; i < 16; ++i)
        if (rec.data.roles[i]) {
          int k = mapped(rec.id, current, i);
          if (k < 0) return false;
          next.roles[k] = rec.data.roles[i];
        }
      rec.data = next;
    } else if constexpr (std::is_same_v<T, Scene>) {
      Scene next = rec.data;
      next.targets = next.owned = 0;
      for (int i = 0; i < 16; ++i)
        if (rec.data.targets & (1u << i)) {
          int k = mapped(rec.id, current, i);
          if (k < 0) return false;
          next.targets |= 1u << k;
          if (rec.data.writable(i)) next.owned |= 1u << k;
        }
      rec.data = next;
    } else if constexpr (std::is_same_v<T, Schedule>) {
      if (!rec.data.kind && rec.data.name[0]) {
        int node = mapped(rec.id, current, rec.data.slot);
        if (node < 0) return false;
        rec.data.slot = node;
      }
    } else
      return false;
  }
  value = rec.data;
  return true;
}
template bool SteinelMesh::record_<uint16_t>(uint32_t, uint16_t&, bool);
template bool SteinelMesh::record_<Schedule>(uint32_t, Schedule&, bool);
bool SteinelMesh::backup_(uint16_t address, int node, Step step, Backup& b, bool save) {
  return record_(0x62000000u | (uint32_t(address) << 8) | (node << 4) | step, b, save);
}
void SteinelMesh::load_group_() {
  if (!catalog_valid_) return;
  for (size_t i = 0; i < 32; i++) record_(SCENE_KEY + i, scenes_[i], false);
  for (int slot = 0; slot < 16; slot++) {
    auto& g = groups_[slot];
    if (record_(GROUP_KEY + slot, g, false) || record_error_ || slot >= 4) continue;
    Binding old;
    if (!global_preferences->make_preference<Binding>(0x53475231 + slot).load(&old) ||
        old.version != Binding{}.version || old.network != catalog_.mesh_uuid ||
        old.app != config_.app_key_index || !protocol::group(old.group))
      continue;
    Group migrated;
    migrated.address = old.group;
    snprintf(migrated.name, sizeof(migrated.name), slot ? "0x%04X" : "Garage", old.group);
    int matched = 0;
    for (int k = 0; k < 2; k++)
      for (int i = 0; i < catalog_.count; i++) {
        auto& n = catalog_.nodes[i];
        if (n.address != old.address[k] || n.uuid != old.ids[k]) continue;
        migrated.roles[i] = 7;
        bool ok = true;
        for (int a = 0; a < 3; a++) {
          int bit = 3 * k + a;
          if (!(old.backups & (1 << bit))) continue;
          Backup b{old.original[k], old.elements[bit], 1};
          ok &= backup_(old.group, i, Step(PUB + a), b, true);
        }
        matched += ok;
      }
    if (matched == 2 && record_(GROUP_KEY + slot, migrated, true)) g = migrated;
  }
  scan_group_();
  record_(0x53230000, editor_.journal, false);
}
bool SteinelMesh::scan_group_() {
  if (!catalog_valid_ || editor_.busy()) return false;
  auto& j = editor_;
  static_cast<Operation&>(j) = Operation{};
  j.members.clear();
  for (uint8_t i = 0; i < catalog_.count; i++) {
    if (!catalog_.nodes[i].selected) continue;
    j.members.emplace_back().node = i;
    // A new scan must prove positive bindings again, even if identity times out.
    // Retry resumes the same scan and never enters here. Keep explicit denials.
    auto& state = node_states_[i];
    auto& page = state.models;
    if (!page) continue;
    if (page.use_count() > 1) {
      page.reset(new (std::nothrow) protocol::ModelPage(*page));
      if (!page) {
        state.composition_at = millis() + 60000;
        continue;
      }
    }
    for (auto& value : page->evidence)
      if (value > 0) value = 0;
  }
  if (j.members.empty()) return false;
  j.step = IDENTITY;
  return true;
}
void SteinelMesh::finish_editor_() {
  auto& j = editor_;
  scenes_[32] = Scene{};
  if (j.action == RECALL) last_recall_ = std::to_string(j.value) + (j.failed ? " ✗" : " ✓");
  if (j.action == NONE && j.change == END && !j.verify && !j.resume) j.finished = millis();
  j.step = j.change = END;
  j.action = NONE;
  j.resume = j.verify = j.preflight = false;
  j.revision = esp_random() | 1;
}
void SteinelMesh::advance_target_() {
  auto& j = editor_;
  while (j.side < j.members.size() && !(j.targets & (1u << j.members[j.side].node))) ++j.side;
  if (j.side >= j.members.size()) {
    finish_editor_();
    return;
  }
  j.ack = false;
  j.preflight = true;
  j.step = j.action == DIM ? EXECUTE : j.action == RECALL ? REGISTER : SETUP;
}
void SteinelMesh::group_done_(bool ok, bool timeout) {
  auto& j = editor_;
  auto& m = j.members[j.side];
  if (j.waiting || j.completed) {
    j.links[m.node].observe(timeout, millis() - j.sent, millis());
    j.history[j.events++ % j.history.size()] = {millis(), m.node, uint8_t(j.step), uint8_t(timeout ? 2 : ok)};
  }
  j.waiting = false;
  j.next = millis() + 220;
  if (!ok) {
    if (timeout)
      m.timeouts++;
    else
      m.errors++;
  }
  if (j.polling) {
    if (!ok) m.current = m.target = -1;
    j.step = END;
    j.polling = false;
    return;
  }
  // Bound extra requests per member on a lossy link. Keep identity retries
  // and all write verification independent of the diagnostic scan budget.
  if (timeout && j.step < CHANGE && j.retries < 2 &&
      (!j.scanning() || j.step == IDENTITY || m.timeouts <= 4)) {
    j.next += 350u << j.retries;
    ++j.retries;
    if (j.step == MOTION) j.probe = j.element;
    return;
  }
  j.retries = 0;
  // An observed disappearance breaks the ownership chain even if the same
  // number is later reused by another controller.
  if (ok && j.step == REGISTER && m.scenes.count >= 0 && !(j.action == DELETE_SCENE && !j.preflight)) {
    for (size_t i = 0; i < 16; ++i) {
      auto& s = scenes_[i];
      if (s.writable(m.node) && !m.scenes.has(s.number)) {
        s.owned &= ~(1u << m.node);
        if (!record_(SCENE_KEY + i, s, true)) j.failed = true;
      }
    }
  }
  if (j.action != NONE) {
    auto& scene = scenes_[j.slot];
    const uint16_t bit = 1u << m.node;
    if (j.step == EXECUTE) {
      j.ack = ok;
      j.preflight = false;
      j.step = j.action == RECALL ? SCENE : j.action == DIM ? LEVEL : REGISTER;
      if (j.step != REGISTER) {
        m.level = m.on = -1;
        if (j.step == SCENE) m.current = m.target = -1;
        j.next = millis() + 1400;
      }
      return;
    }
    if (j.preflight) {
      if (ok && j.step == SETUP && m.setup == 1) {
        j.step = REGISTER;
        return;
      }
      if (ok && j.step == REGISTER && allowed(j.action, scene, m)) {
        j.step = j.action == CREATE || j.action == OVERWRITE ? LEVEL : EXECUTE;
        return;
      }
      if (ok && j.step == LEVEL) {
        j.step = OUTPUT;
        return;
      }
      if (ok && j.step == OUTPUT) {
        j.step = EXECUTE;
        return;
      }
      ok = false;
    } else if (j.action == RECALL || j.action == DIM) {
      if (j.step == SCENE) {
        j.step = LEVEL;
        return;
      }
      if (j.step == LEVEL) {
        j.step = OUTPUT;
        return;
      }
      const auto& n = catalog_.nodes[m.node];
      ok = (protocol::output_element(n) < 0 || m.on >= 0) &&
           (protocol::element_with(n, protocol::LIGHTNESS) < 0 || m.level >= 0) &&
           (j.action == DIM ? m.level == j.value : m.current == j.value && m.target == 0);
    } else {
      ok = ok && j.ack && m.scenes.has(j.value) == (j.action != DELETE_SCENE);
      if (ok) {
        auto updated = scene;
        if (j.action == DELETE_SCENE) {
          m.full = false;
          updated.owned &= ~bit;
          updated.targets &= ~bit;
        } else
          updated.owned |= bit;
        if (!updated.targets) {
          updated = Scene{};
          updated.name[0] = '~';
        }
        if (record_(SCENE_KEY + j.slot, updated, true))
          scene = updated;
        else
          ok = false;
      }
    }
    if (j.action != RECALL && j.action != DIM) {
      j.journal.pending &= ~bit;
      if (!ok) j.journal.failed |= bit;
      if (!record_(0x53230000, j.journal, true)) ok = false;
    }
    m.result = ok;
    j.failed |= !ok;
    ++j.side;
    advance_target_();
    return;
  }
  if (j.change != END) {
    if (j.step == CHANGE) {
      j.step = j.change;
      return;
    }
    bool matches =
        ok && (j.change == PUB ? m.pub.same(j.preflight ? j.before : j.after)
                               : m.subscriptions(j.change).has(j.address) == (j.preflight == j.remove));
    if (j.preflight && matches) {
      j.preflight = false;
      j.step = CHANGE;
      return;
    }
    if (matches && j.restore && j.change != PUB) {
      Backup cleared{};
      matches = backup_(j.address, m.node, j.change, cleared, true);
    }
    if (matches && j.change == PUB) {
      auto& addr = catalog_.nodes[m.node].elements[j.element].sensor_group;
      addr = protocol::group(m.pub.address) ? m.pub.address : 0;
      matches = save_catalog_(catalog_);
      if (matches && j.restore) {
        Backup cleared{};
        matches = backup_(j.address, m.node, j.change, cleared, true);
      }
      keys_bound_pending_ = true;
      keys_bound_at_ = millis() + 100;
    }
    m.result = matches;
    j.failed = !matches;
    finish_editor_();
    return;
  }
  if (j.step == MODE || j.step == ACTUATE) {
    if (!ok) j.failed = true;
    if (j.step == MODE && ok) {
      j.step = ACTUATE;
      return;
    }
    j.verify = true;
    j.step = LC;
    j.next = millis() + 1200;
    for (auto& v : j.members)
      if (j.targets & (1u << v.node)) v.on = v.mode = v.om = -1;
    return;
  }
  if (timeout && j.step == IDENTITY) {
    m.identity = false;
    j.step = OUTPUT;  // skip the rest of an unreachable device's diagnostic sweep
  }
  if (j.step == MOTION && m.sensor == 255 && j.probe < catalog_.nodes[m.node].element_count) return;
  if (j.step < OUTPUT) {
    j.step = Step(j.step + 1);
    return;
  }
  if (j.verify && (j.targets & (1u << m.node))) {
    m.result = m.mode == (j.requested == 0) && (j.requested == 0 ? m.om == 1 : m.on == (j.requested == 1)) &&
               m.on >= 0;
    j.failed |= !m.result;
  }
  ++j.side;
  while (j.verify && j.side < j.members.size() && !(j.targets & (1u << j.members[j.side].node))) ++j.side;
  if (j.side < j.members.size()) {
    j.probe = 0;
    j.step = j.verify ? LC : IDENTITY;
    return;
  }
  finish_editor_();
}
bool SteinelMesh::advance_group_(uint32_t now) {
  std::lock_guard<std::mutex> lock(node_mutex_);
  auto& j = editor_;
  if (!j.busy() || reboot_pending_.load()) return false;
  if (j.completed) {
    group_done_(j.reply_ok, j.timed_out);
    j.completed = false;
    return true;
  }
  if (j.waiting) {
    if (access_operation_.load() == AccessOperation::NONE) group_done_(false, true);
    return true;
  }
  // Reserve the next access window for confirmations of interactive writes.
  if (j.action == NONE && j.change == END && !j.verify && node_priority_burst_ < 8)
    for (int i = 0; i < catalog_.count; ++i) {
      auto& state = node_states_[i];
      if (catalog_.nodes[i].selected && state.verify_fields && !state.mode.writing &&
          protocol::composition_allows(state.composition_checked, state.composition_matches))
        return false;
    }
  if (node_queue_count_ || node_write_pending_ || node_completion_pending_.load() ||
      access_operation_.load() != AccessOperation::NONE)
    return false;
  if (protocol::deadline_pending(now, j.next) || protocol::deadline_pending(now, node_next_request_at_))
    return true;
  auto& m = j.members[j.side];
  const auto& n = catalog_.nodes[m.node];
  Step s = j.step == CHANGE ? j.change : j.step;
  if (j.resume && m.known(s)) {
    group_done_(true);
    j.next = now;
    return true;
  }
  int e = element(n, m, s);
  if (s == EXECUTE) e = protocol::element_with(n, j.action == DIM ? protocol::LIGHTNESS : protocol::SCENE);
  if (s == SETUP && e >= 0 && !(m.caps[e] & protocol::SCENE_SETUP)) {
    if (m.identity) m.setup = 0;
    group_done_(j.action == NONE);
    return true;
  }
  if (s == MOTION) {
    // A recent authenticated publication is also evidence of the sensor element.
    const auto& state = node_states_[m.node];
    if (state.motion >= 0 && state.motion_element < n.element_count && state.value_seen[6] &&
        millis() - state.value_seen[6] < state.stale_after) {
      m.sensor = state.motion_element;
      m.sensor_seen = true;
      group_done_(true);
      return true;
    }
    while (j.probe < n.element_count && !(n.elements[j.probe].capabilities & protocol::SENSOR)) ++j.probe;
    e = j.probe++;
  }
  if (e < 0 || e >= n.element_count) {
    group_done_(true);
    j.next = now;
    return true;
  }
  j.element = e;
  j.destination = n.address + e;
  j.model = model(s);
  esp_ble_mesh_client_common_param_t p{};
  p.ctx.net_idx = config_.net_key_index;
  p.ctx.app_idx = config_.app_key_index;
  p.ctx.send_ttl = 7;
  p.ctx.addr = j.destination;
  p.msg_timeout = s == IDENTITY ? 4000 : j.links[m.node].deadline();
  if (j.scanning() && s != IDENTITY) p.msg_timeout = std::min<int32_t>(p.msg_timeout, 1800);
  esp_ble_mesh_cfg_client_get_state_t get{};
  esp_ble_mesh_cfg_client_set_state_t set{};
  esp_ble_mesh_light_client_set_state_t light{};
  esp_ble_mesh_generic_client_set_state_t generic{};
  p.model = node_model_(3);
  esp_ble_mesh_time_scene_client_set_state_t write{};
  if (s == EXECUTE) {
    if (j.action == DIM) {
      p.model = node_model_(2);
      p.opcode = ESP_BLE_MESH_MODEL_OP_LIGHT_LIGHTNESS_SET;
      light.lightness_set.lightness = j.value;
      light.lightness_set.tid = next_tid_();
      j.status = ESP_BLE_MESH_MODEL_OP_LIGHT_LIGHTNESS_STATUS;
    } else {
      p.model = node_model_(255);
      j.status = ESP_BLE_MESH_MODEL_OP_SCENE_REGISTER_STATUS;
      if (j.action == RECALL) {
        p.opcode = ESP_BLE_MESH_MODEL_OP_SCENE_RECALL;
        write.scene_recall.scene_number = j.value;
        write.scene_recall.tid = next_tid_();
        j.status = ESP_BLE_MESH_MODEL_OP_SCENE_STATUS;
      } else if (j.action == DELETE_SCENE) {
        p.opcode = ESP_BLE_MESH_MODEL_OP_SCENE_DELETE;
        write.scene_delete.scene_number = j.value;
      } else {
        p.opcode = ESP_BLE_MESH_MODEL_OP_SCENE_STORE;
        write.scene_store.scene_number = j.value;
      }
    }
  } else if (s == IDENTITY || (s >= PUB && s <= VENDOR_SENSOR_BIND)) {
    p.model = node_model_(0);
    p.ctx.addr = n.address;
    p.ctx.app_idx = ESP_BLE_MESH_KEY_DEV;
    p.model->keys[0] = ESP_BLE_MESH_KEY_DEV;
    if (s == IDENTITY) {
      p.opcode = ESP_BLE_MESH_MODEL_OP_COMPOSITION_DATA_GET;
      j.status = ESP_BLE_MESH_MODEL_OP_COMPOSITION_DATA_STATUS;
    } else if (s >= SETUP) {
      if (s == SETUP)
        m.setup = -1;
      else
        m.bindings[s - TIME_BIND] = -1;
      if (s == VENDOR_LC_BIND || s == VENDOR_SENSOR_BIND) {
        p.opcode = ESP_BLE_MESH_MODEL_OP_VENDOR_MODEL_APP_GET;
        j.status = ESP_BLE_MESH_MODEL_OP_VENDOR_MODEL_APP_LIST;
        get.vnd_model_app_get = {j.destination, j.model, 0x0563};
      } else {
        p.opcode = ESP_BLE_MESH_MODEL_OP_SIG_MODEL_APP_GET;
        j.status = ESP_BLE_MESH_MODEL_OP_SIG_MODEL_APP_LIST;
        get.sig_model_app_get = {j.destination, j.model};
      }
    } else if (s == PUB) {
      j.status = ESP_BLE_MESH_MODEL_OP_MODEL_PUB_STATUS;
      if (j.step == CHANGE) {
        auto v = j.after;
        p.opcode = ESP_BLE_MESH_MODEL_OP_MODEL_PUB_SET;
        set.model_pub_set = {j.destination, v.address,  v.index, v.credential, v.ttl,
                             v.period,      v.transmit, j.model, 0xffff};
      } else {
        p.opcode = ESP_BLE_MESH_MODEL_OP_MODEL_PUB_GET;
        get.model_pub_get = {j.destination, j.model, 0xffff};
        m.pub_known = false;
      }
    } else if (j.step == CHANGE) {
      j.status = ESP_BLE_MESH_MODEL_OP_MODEL_SUB_STATUS;
      if (j.remove) {
        p.opcode = ESP_BLE_MESH_MODEL_OP_MODEL_SUB_DELETE;
        set.model_sub_delete = {j.destination, j.address, j.model, 0xffff};
      } else {
        p.opcode = ESP_BLE_MESH_MODEL_OP_MODEL_SUB_ADD;
        set.model_sub_add = {j.destination, j.address, j.model, 0xffff};
      }
    } else {
      p.opcode = ESP_BLE_MESH_MODEL_OP_SIG_MODEL_SUB_GET;
      j.status = ESP_BLE_MESH_MODEL_OP_SIG_MODEL_SUB_LIST;
      get.sig_model_sub_get = {j.destination, j.model};
      m.subscriptions(s).count = -1;
    }
  } else
    switch (s) {
      case MOTION:
        p.model = node_model_(6);
        p.opcode = ESP_BLE_MESH_MODEL_OP_SENSOR_GET;
        j.status = ESP_BLE_MESH_MODEL_OP_SENSOR_STATUS;
        break;
      case LEVEL:
        p.model = node_model_(2);
        p.opcode = ESP_BLE_MESH_MODEL_OP_LIGHT_LIGHTNESS_GET;
        j.status = ESP_BLE_MESH_MODEL_OP_LIGHT_LIGHTNESS_STATUS;
        break;
      case REGISTER:
        m.scenes.count = -1;
        p.model = node_model_(255);
        p.opcode = ESP_BLE_MESH_MODEL_OP_SCENE_REGISTER_GET;
        j.status = ESP_BLE_MESH_MODEL_OP_SCENE_REGISTER_STATUS;
        break;
      case SCENE:
        p.model = node_model_(255);
        p.opcode = ESP_BLE_MESH_MODEL_OP_SCENE_GET;
        j.status = ESP_BLE_MESH_MODEL_OP_SCENE_STATUS;
        break;
      case LC:
        p.opcode = ESP_BLE_MESH_MODEL_OP_LIGHT_LC_MODE_GET;
        j.status = ESP_BLE_MESH_MODEL_OP_LIGHT_LC_MODE_STATUS;
        break;
      case OM:
        p.opcode = ESP_BLE_MESH_MODEL_OP_LIGHT_LC_OM_GET;
        j.status = ESP_BLE_MESH_MODEL_OP_LIGHT_LC_OM_STATUS;
        break;
      case OUTPUT:
        p.model = node_model_(1);
        p.opcode = ESP_BLE_MESH_MODEL_OP_GEN_ONOFF_GET;
        j.status = ESP_BLE_MESH_MODEL_OP_GEN_ONOFF_STATUS;
        break;
      case MODE:
      case ACTUATE: {
        p.ctx.addr = j.address;
        esp_err_t result;
        if (s == ACTUATE && j.requested != 0) {
          p.model = node_model_(1);
          p.opcode = ESP_BLE_MESH_MODEL_OP_GEN_ONOFF_SET_UNACK;
          generic.onoff_set.onoff = j.requested == 1;
          generic.onoff_set.tid = next_tid_();
          result = esp_ble_mesh_generic_client_set_state(&p, &generic);
        } else {
          if (s == MODE && j.requested == 0) {
            p.opcode = ESP_BLE_MESH_MODEL_OP_LIGHT_LC_OM_SET_UNACK;
            light.lc_om_set.mode = 1;
          } else {
            p.opcode = ESP_BLE_MESH_MODEL_OP_LIGHT_LC_MODE_SET_UNACK;
            light.lc_mode_set.mode = j.requested == 0;
          }
          result = esp_ble_mesh_light_client_set_state(&p, &light);
        }
        group_done_(record_send_result_(result));
        return true;
      }
      default:
        return false;
    }
  if (!begin_access_operation_(AccessOperation::GROUP, p.opcode)) return true;
  j.sent = now;
  j.waiting = true;
  j.source = p.ctx.addr;
  access_deadline_.store(now + p.msg_timeout + 750);
  esp_ble_mesh_sensor_client_get_state_t sensor{};
  esp_ble_mesh_light_client_get_state_t l{};
  esp_ble_mesh_generic_client_get_state_t g{};
  esp_ble_mesh_time_scene_client_get_state_t scene{};
  auto result = s == EXECUTE       ? (j.action == DIM ? esp_ble_mesh_light_client_set_state(&p, &light)
                                                      : esp_ble_mesh_time_scene_client_set_state(&p, &write))
                : j.step == CHANGE ? esp_ble_mesh_config_client_set_state(&p, &set)
                : s == MOTION      ? esp_ble_mesh_sensor_client_get_state(&p, &sensor)
                : s == SCENE || s == REGISTER      ? esp_ble_mesh_time_scene_client_get_state(&p, &scene)
                : s == LEVEL || s == LC || s == OM ? esp_ble_mesh_light_client_get_state(&p, &l)
                : s == OUTPUT                      ? esp_ble_mesh_generic_client_get_state(&p, &g)
                                                   : esp_ble_mesh_config_client_get_state(&p, &get);
  if (!record_access_send_result_(AccessOperation::GROUP, p.opcode, result)) group_done_(false);
  return true;
}
bool SteinelMesh::group_reply_(esp_ble_mesh_client_common_param_t* p, int family, const void* value,
                               bool timeout) {
  std::lock_guard<std::mutex> lock(node_mutex_);
  auto& j = editor_;
  if (!p || !j.waiting ||
      !protocol::matching_reply(j.source, access_opcode_.load(), j.status, 0, p->ctx.addr, p->opcode,
                                timeout ? 0 : p->ctx.recv_op, 0, !timeout))
    return false;
  auto& m = j.members[j.side];
  const auto& n = catalog_.nodes[m.node];
  bool ok = false;
  if (!timeout) {
    m.rssi = p->ctx.recv_rssi;
    m.rtt = millis() - j.sent;
    if (family == 0) {
      auto& c = *static_cast<const esp_ble_mesh_cfg_client_common_cb_param_t*>(value);
      if (j.step == IDENTITY) {
        auto* buf = c.comp_data_status.composition_data;
        uint8_t count = 0;
        ok = buf && c.comp_data_status.page == 0 &&
             protocol::composition(buf->data, buf->len, m.caps, count, true, true) && count == n.element_count &&
             protocol::le16(buf->data) == 0x0563 &&
             (!n.product_id || protocol::le16(buf->data + 2) == n.product_id);
        for (int i = 0; i < n.element_count; i++)
          if (!protocol::matching_models(n.elements[i].capabilities, m.caps[i])) ok = false;
        m.identity = ok;
        if (ok) {
          auto& state = node_states_[m.node];
          state.models = protocol::ModelPage::copy(buf->data, buf->len, state.models);
          if (!state.models) state.composition_at = millis() + 60000;
          state.company = protocol::le16(buf->data);
          state.product = protocol::le16(buf->data + 2);
          state.composition_version = protocol::le16(buf->data + 4);
          state.composition_checked = state.composition_matches = true;
          uint8_t major, minor, patch;
          if (protocol::firmware_from_vid(state.company, state.product, state.composition_version, major,
                                          minor, patch))
            std::snprintf(state.firmware, sizeof(state.firmware), "%u.%u.%u", major, minor, patch);
          state.dirty = true;
        }
      } else if (j.step >= SETUP && j.step <= VENDOR_SENSOR_BIND) {
        auto& v = c.model_app_list;
        const uint16_t company = j.step == VENDOR_LC_BIND || j.step == VENDOR_SENSOR_BIND ? 0x0563 : 0xffff;
        if (v.element_addr != j.destination || v.model_id != j.model || v.company_id != company) return true;
        if ((ok = !v.status && v.app_idx && v.app_idx->len % 3 != 1)) {
          bool bound = app_bound(v.app_idx->data, v.app_idx->len, config_.app_key_index);
          if (j.step >= LC_SETUP_BIND) {
            auto& state = node_states_[m.node];
            ok = protocol::ModelPage::record(state.models, j.element, company, j.model, config_.app_key_index, bound);
            if (!state.models) state.composition_at = millis() + 60000;
          }
          if (j.step == SETUP)
            m.setup = bound;
          else
            m.bindings[j.step - TIME_BIND] = bound;
        }
      } else if (j.step == PUB || (j.step == CHANGE && j.change == PUB)) {
        auto& v = c.model_pub_status;
        if (v.element_addr != j.destination || v.model_id != j.model) return true;
        if ((ok = v.status == 0) && j.step == PUB) {
          m.pub = {v.publish_addr, v.app_idx, v.cred_flag, v.ttl, v.period, v.transmit};
          m.pub_known = true;
        }
      } else if (j.step == CHANGE) {
        auto& v = c.model_sub_status;
        if (v.element_addr != j.destination || v.model_id != j.model || v.sub_addr != j.address) return true;
        ok = v.status == 0;
      } else {
        auto& v = c.model_sub_list;
        if (v.element_addr != j.destination || v.model_id != j.model) return true;
        auto* b = v.sub_addr;
        ok = !v.status && m.subscriptions(j.step).parse(b ? b->data : nullptr, b ? b->len : 0);
      }
    } else if (family == 4) {
      auto& c = *static_cast<const esp_ble_mesh_time_scene_client_status_cb_t*>(value);
      if (j.step == REGISTER || (j.step == EXECUTE && j.action != RECALL)) {
        auto& v = c.scene_register_status;
        auto* b = v.scenes;
        ok = !v.status_code && m.scenes.parse(b ? b->data : nullptr, b ? b->len : 0, true);
        if (j.step == EXECUTE) {
          if (v.status_code == 1) m.full = true;
          ok = ok && m.scenes.has(j.value) == (j.action != DELETE_SCENE);
        }
      } else {
        auto& v = c.scene_status;
        if ((ok = !v.status_code)) {
          m.current = v.current_scene;
          m.target = v.op_en ? v.target_scene : 0;
        }
      }
    } else if (family == 2) {
      auto* b = static_cast<const esp_ble_mesh_sensor_client_status_cb_t*>(value)
                    ->sensor_status.marshalled_sensor_data;
      ok = b && m.motion(j.element, b->data, b->len);
    } else {
      auto& state = node_states_[m.node];
      if (family == 1) {
        int v = static_cast<const esp_ble_mesh_gen_client_status_cb_t*>(value)->onoff_status.present_onoff;
        if ((ok = v <= 1)) {
          m.on = state.on = v;
          state.value_seen[0] = millis();
        }
      } else {
        auto& c = *static_cast<const esp_ble_mesh_light_client_status_cb_t*>(value);
        if (j.step == LEVEL || j.step == EXECUTE) {
          m.level = state.brightness = c.lightness_status.present_lightness;
          state.brightness_known = true;
          state.value_seen[1] = millis();
          ok = true;
        } else if (j.step == OM) {
          if ((ok = c.lc_om_status.mode <= 1)) m.om = c.lc_om_status.mode;
        } else if ((ok = c.lc_mode_status.mode <= 1)) {
          m.mode = state.automatic = c.lc_mode_status.mode;
          state.value_seen[2] = millis();
        }
      }
      if (ok) {
        state.dirty = true;
        state.last_seen = millis();
      }
    }
  }
  if (ok) {
    mesh_rx_messages_.fetch_add(1);
    record_mesh_rssi_(p->ctx);
  }
  complete_access_operation_(p->opcode, ok);
  // Run state transitions and persistent writes on the application task.
  j.waiting = false;
  j.completed = true;
  j.reply_ok = ok;
  j.timed_out = timeout;
  return true;
}
SteinelMesh::GarageState SteinelMesh::garage_state() {
  std::lock_guard<std::mutex> lock(node_mutex_);
  GarageState out;
  auto& g = groups_[0];
  auto mask = g.lights();
  if (!mask) return out;
  bool first = true, valid = true;
  for (auto& m : editor_.members) {
    if (!(mask & (1u << m.node))) continue;
    mask &= ~(1u << m.node);
    auto& s = node_states_[m.node];
    valid &= m.controllable(g.address) && s.was_available &&
             (!(g.roles[m.node] & 1) || m.linked(g.address, config_.app_key_index));
    int mode = s.automatic == 1 && m.om == 1 ? 0 : s.automatic == 0 && s.on >= 0 ? s.on ? 1 : 2 : -1;
    if (first || out.output == s.on)
      out.output = s.on;
    else
      out.output = -1;
    if (first || out.mode == mode)
      out.mode = mode;
    else
      out.mode = -1;
    if (first || s.motion == 1)
      out.motion = s.motion;
    else if (out.motion != 1 && s.motion < 0)
      out.motion = -1;
    first = false;
  }
  out.valid = valid && !mask;
  out.sync = editor_.busy()                   ? "Pending"
             : !out.valid                     ? "Missing reply or subscription"
             : out.mode < 0 || out.output < 0 ? "Mismatch"
                                              : "OK";
  return out;
}
bool SteinelMesh::garage_mode(int mode) {
  std::lock_guard<std::mutex> lock(node_mutex_);
  if (editor_.busy()) return false;
  editor_.slot = 0;
  return group_mode_(mode);
}
bool SteinelMesh::group_mode_(int mode) {
  auto& j = editor_;
  auto& g = groups_[j.slot];
  auto mask = g.lights();
  if (!mask || mode < 0 || mode > 2 || j.busy() || !mesh_ready_.load() || reboot_pending_.load())
    return false;
  for (auto& m : j.members) {
    if (!(mask & (1u << m.node))) continue;
    auto& state = node_states_[m.node];
    if (!m.controllable(g.address) || !state.was_available ||
        !protocol::composition_allows(state.composition_checked, state.composition_matches))
      return false;
    mask &= ~(1u << m.node);
  }
  if (mask) return false;
  j.address = g.address;
  j.targets = g.lights();
  j.side = 0;
  while (!(j.targets & (1u << j.members[j.side].node))) ++j.side;
  j.failed = false;
  j.requested = mode;
  j.step = MODE;
  for (auto& m : j.members) m.result = -1;
  return true;
}
bool SteinelMesh::run_scene_(uint8_t slot, Action action, uint16_t targets) {
  auto& j = editor_;
  if (!targets || j.busy() || !mesh_ready_.load() || reboot_pending_.load() || slot >= scenes_.size())
    return false;
  auto& s = scenes_[slot];
  if (targets & ~s.targets || (action != RECALL && catalog_.protected_scene(s.number))) return false;
  uint16_t remaining = targets;
  for (auto& m : j.members)
    if (remaining & (1u << m.node)) {
      if (!catalog_.nodes[m.node].selected || !allowed(action, s, m)) return false;
      remaining &= ~(1u << m.node);
    }
  if (remaining) return false;
  if (action != RECALL) {
    Journal entry{s.number, targets, 0, uint8_t(action)};
    if (!record_(0x53230000, entry, true)) return false;
    j.journal = entry;
  }
  j.slot = slot;
  j.action = action;
  j.targets = targets;
  j.value = s.number;
  j.failed = false;
  j.side = 0;
  for (auto& m : j.members) m.result = -1;
  if (action == RECALL) last_recall_ = std::to_string(s.number) + " …";
  advance_target_();
  return true;
}
bool SteinelMesh::recall_scene(uint8_t slot) {
  std::lock_guard<std::mutex> lock(node_mutex_);
  if (slot < 16 && run_scene_(slot, RECALL, scenes_[slot].targets)) return true;
  if (!editor_.busy()) last_recall_ = "✗";
  return false;
}
std::string SteinelMesh::scene_status(bool result) {
  std::lock_guard<std::mutex> lock(node_mutex_);
  if (result) return last_recall_;
  std::string out;
  for (auto& m : editor_.members) {
    if (!out.empty()) out += ", ";
    out += std::to_string(catalog_.nodes[m.node].address) + "=" +
           (m.current < 0 ? "?" : std::to_string(m.current));
  }
  return out;
}
void SteinelMesh::handle_groups_(AsyncWebServerRequest* request, bool scenes) {
  using std::to_string;
  const auto number = [&](const char* key, uint32_t max = 65535) {
    std::string v = request->arg(key).c_str();
    uint32_t x;
    return protocol::decimal_u32(v.data(), v.size(), 0, max, x) ? x : UINT32_MAX;
  };
  std::unique_lock<std::mutex> lock(node_mutex_);
  auto& j = editor_;
  auto app = config_.app_key_index;
  auto known = [&](uint16_t address) {
    for (auto& m : j.members) {
      if (m.pub_known && m.pub.address == address) return true;
      for (auto s : {LC_SUB, ON_SUB, DIM_SUB, SCENE_SUB})
        if (m.subscriptions(s).has(address)) return true;
    }
    for (auto& n : catalog_.nodes)
      for (auto& e : n.elements)
        if (e.sensor_group == address) return true;
    return false;
  };
  if (request->method() == HTTP_POST) {
    std::string action = request->arg("action").c_str(), name = request->arg("name").c_str();
    auto index = number("index", scenes ? 31 : 15), value = number("value"), targets = number("targets");
    bool preview = false;
    int destination = -1;
    auto apply = [&]() {
      if (!mesh_ready_.load() || reboot_pending_.load() || j.busy()) return false;
      if (action == "scan") return scan_group_();
      if (!fresh(j) || !j.revision || number("revision", UINT32_MAX) != j.revision) return false;
      if (action == "retry") {
        j.side = j.probe = 0;
        j.resume = true;
        j.step = IDENTITY;
        for (auto& m : j.members) m.timeouts = m.errors = 0;
        return true;
      }
      if (name.size() > 32 || action.size() > 16 || index == UINT32_MAX) return false;
      for (unsigned char c : name)
        if (c < 32 || c == '"' || c == '\\') return false;
      std::string spec = scenes ? "s" : "g";
      for (auto key : {"action", "index", "value", "targets", "node", "model", "roles", "replace", "adopt",
                       "revision", "name"}) {
        std::string a = request->arg(key).c_str();
        if (a.size() > 48) return false;
        spec += to_string(a.size()) + "#" + a;
      }
      auto confirm = [&]() {
        if (number("preview") == 1) {
          preview_ = spec;
          token_ = esp_random() | 1;
          preview = true;
          return false;
        }
        bool ok = token_ && number("confirm", UINT32_MAX) == token_ && preview_ == spec;
        token_ = 0;
        preview_.clear();
        return ok;
      };
      auto commit = [&](auto& old, auto updated, uint32_t key) {
        if (!confirm() || !record_(key ^ 0x08000000, old, true) || !record_(key, updated, true)) return false;
        old = updated;
        j.revision = esp_random() | 1;
        j.failed = false;
        return true;
      };
      uint16_t verified = 0;
      for (auto& m : j.members)
        if (m.identity && catalog_.nodes[m.node].selected) verified |= 1u << m.node;
      if (scenes) {
        auto& s = scenes_[index];
        if (!targets || (targets & ~verified) || !value || value > 65535) return false;
        if (action == "create" || action == "continue" || action == "overwrite") {
          for (auto& m : j.members)
            if (targets & (1u << m.node)) {
              auto& n = catalog_.nodes[m.node];
              if ((protocol::output_element(n) >= 0 && m.on < 0) ||
                  (protocol::element_with(n, protocol::LIGHTNESS) >= 0 && m.level < 0))
                return false;
            }
        }
        if (action == "discard" && s.number == value && s.targets == targets && !s.owned)
          return commit(s, Scene{"~"}, SCENE_KEY + index);
        if (!s.number && s.name[0]) return false;
        if (action == "targets" && s.number == value && !(s.owned & ~targets)) {
          Scene next = s;
          next.targets = targets;
          for (auto& other : scenes_)
            if (&other != &s && other.number == value && (other.targets & targets)) return false;
          for (auto& m : j.members)
            if ((targets & (1u << m.node)) && !(s.targets & (1u << m.node)) &&
                !allowed(index < 16 ? CREATE : RECALL, next, m))
              return false;
          return commit(s, next, SCENE_KEY + index);
        }
        if (action == "rename" || action == "create") {
          bool create = action == "create";
          if (name.empty() || (create && (index >= 16 || s.number || catalog_.protected_scene(value)))) return false;
          if (s.number && (s.number != value || s.targets != targets)) return false;
          if (!s.number && !create && index < 16) return false;
          for (auto& other : scenes_)
            if (&other != &s && other.number == value && (other.targets & targets)) return false;
          Scene next = s;
          next.number = value;
          next.targets = targets;
          memset(next.name, 0, sizeof(next.name));
          strcpy(next.name, name.c_str());
          for (auto& m : j.members)
            if (targets & (1u << m.node)) {
              if (!allowed(create ? CREATE : RECALL, next, m)) return false;
            }
          if (!commit(s, next, SCENE_KEY + index)) return false;
          return !create || run_scene_(index, CREATE, targets);
        }
        if (action == "recall" && (!s.number || s.number != value || (targets & ~s.targets))) {
          Scene raw;
          raw.number = value;
          raw.targets = targets;
          for (auto& m : j.members)
            if ((targets & (1u << m.node)) && !allowed(RECALL, raw, m)) return false;
          if (!confirm()) return false;
          scenes_[32] = raw;
          return run_scene_(32, RECALL, targets);
        }
        if (s.number != value || (targets & ~s.targets)) return false;
        Action op = action == "recall"      ? RECALL
                    : action == "delete"    ? DELETE_SCENE
                    : action == "overwrite" ? OVERWRITE
                    : action == "continue"  ? CREATE
                                            : NONE;
        if (op == NONE || (op == CREATE && (index >= 16 || (s.owned & targets)))) return false;
        for (auto& m : j.members)
          if ((targets & (1u << m.node)) && !allowed(op, s, m)) return false;
        return confirm() && run_scene_(index, op, targets);
      }
      auto& g = groups_[index];
      if (action == "save") {
        if (!g.address && g.name[0]) return false;
        if (value > 65535 || !protocol::group(value) || name.empty() || (g.address && value != g.address))
          return false;
        for (auto& other : groups_)
          if (&other != &g && other.address == value) return false;
        if (!g.address && known(value) && number("adopt") != value) return false;
        std::string roles = request->arg("roles").c_str();
        if (roles.size() != 16) return false;
        Group next;
        next.address = value;
        strcpy(next.name, name.c_str());
        bool any = false;
        for (int i = 0; i < 16; i++) {
          auto c = roles[i];
          if (!isxdigit((unsigned char)c)) return false;
          auto r = next.roles[i] = c <= '9' ? c - '0' : tolower(c) - 'a' + 10;
          if (!r) continue;
          if (!(verified & (1u << i))) return false;
          any = true;
        }
        return any && commit(g, next, GROUP_KEY + index);
      }
      if (!g.address) return false;
      if (action == "forget") return commit(g, Group{"~"}, GROUP_KEY + index);
      if (action == "mode" || action == "dim") {
        if (!g.lights() || (g.lights() & ~verified)) return false;
        for (auto& m : j.members)
          if (g.roles[m.node] & 4) {
            if (action == "dim" ? m.level < 0 : !m.controllable(g.address)) return false;
          }
        if (value > (action == "mode" ? 2u : 65535u) || !confirm()) return false;
        j.slot = index;
        if (action == "mode") return group_mode_(value);
        for (auto& m : j.members) m.result = -1;
        j.action = DIM;
        j.targets = g.lights();
        j.value = value;
        j.failed = false;
        j.side = 0;
        advance_target_();
        return true;
      }
      auto node = number("node", 15), model_id = number("model", SCENE_SUB);
      if (node > 15 || model_id < PUB || model_id > SCENE_SUB || !(verified & (1u << node))) return false;
      auto step = Step(model_id);
      bool restore = action == "restore", remove = action == "remove";
      if (!restore && !remove && (action != "apply" || !(g.roles[node] & role(step)))) return false;
      for (size_t i = 0; i < j.members.size(); i++) {
        auto& m = j.members[i];
        if (m.node != node) continue;
        auto e = element(catalog_.nodes[node], m, step);
        if (e < 0) return false;
        Backup b;
        backup_(g.address, node, step, b, false);
        if (restore) {
          if (!b.direction || b.element != e) return false;
          remove = b.direction == 1;
        }
        Publication after{};
        if (step == PUB) {
          if (!m.pub_known || (m.pub.address && (!protocol::group(m.pub.address) || m.pub.index != app)))
            return false;
          if (restore) {
            if (!m.pub.same(remove ? b.original.to(g.address, app) : Publication{})) return false;
            after = b.original;
          } else {
            if ((m.pub.address == g.address) != remove) return false;
            if (!remove) after = m.pub.to(g.address, app);
          }
          if (m.pub.address && number("replace") != m.pub.address) return false;
        } else {
          auto& l = m.subscriptions(step);
          if (l.count < 0 || l.has(g.address) != remove || (!remove && l.count >= 16)) return false;
        }
        destination = step == PUB ? after.address : remove ? 0 : g.address;
        if (step == PUB) {
          std::array<uint16_t, protocol::MAX_GROUPS> subscribed{};
          size_t count = 0;
          for (int k = 0; k < catalog_.count; ++k) {
            const auto& n = catalog_.nodes[k];
            if (!n.selected) continue;
            for (int el = 0; el < n.element_count; ++el) {
              auto addr = (uint32_t(k) == node && el == e) ? after.address : n.elements[el].sensor_group;
              if (protocol::group(addr) && !protocol::add_group(subscribed, count, addr)) return false;
            }
          }
        }
        if (!confirm()) return false;
        if (!restore) {
          Backup original{m.pub, uint8_t(e), uint8_t(remove ? 2 : 1)};
          if (!backup_(g.address, node, step, original, true)) return false;
        }
        for (auto& v : j.members) v.result = -1;
        j.address = g.address;
        j.before = m.pub;
        j.after = after;
        j.side = i;
        j.step = j.change = step;
        j.preflight = true;
        j.restore = restore;
        j.remove = remove;
        j.failed = false;
        return true;
      }
      return false;
    };
    record_error_ = 0;
    bool ok = apply();
    const int error = record_error_;
    auto token = token_;
    lock.unlock();
    if (error) return send_json_(request, error, "{}");
    return send_json_(
        request, ok || preview ? 200 : 409,
        preview ? "{\"token\":" + to_string(token) + ",\"destination\":" + to_string(destination) + "}"
        : ok    ? "{}"
                : "{\"message\":\"Scan devices\"}");
  }
  auto recovery = number("recovery", 15);
  if (!scenes && recovery < 16) {
    auto address = groups_[recovery].address;
    std::string out = "{\"backups\":[";
    if (address)
      for (auto& m : j.members) {
        int mask = 0;
        for (int k = 0; k < 5; k++) {
          Backup b;
          if (backup_(address, m.node, Step(PUB + k), b, false) && b.direction) mask |= 1 << k;
          if (record_error_) {
            int error = record_error_;
            lock.unlock();
            return send_json_(request, error, "{}");
          }
        }
        if (out.back() != '[') out += ",";
        out += to_string(mask);
      }
    out += "]}";
    lock.unlock();
    return send_json_(request, 200, out);
  }
  struct Row {
    Member member;
    Link link;
    std::array<protocol::Element, protocol::MAX_ELEMENTS> elements;
    uint32_t composition_version, supported;
    uint16_t address;
    uint8_t element_count;
  };
  auto* raw = static_cast<httpd_req_t*>(*request);
  struct Definitions {
    explicit Definitions(httpd_req_t* request) : writer(request) {}
    StatusJsonWriter writer;
    decltype(groups_) groups;
    decltype(scenes_) scenes;
  };
  const size_t count = j.members.size();
  std::unique_ptr<Row[]> rows(new (std::nothrow) Row[count]);
  std::unique_ptr<Definitions> defs(new (std::nothrow) Definitions(raw));
  if (!rows || !defs) {
    lock.unlock();
    return send_json_(request, 503, "{}");
  }
  defs->groups = groups_;
  defs->scenes = scenes_;
  for (size_t i = 0; i < count; ++i) {
    auto& m = j.members[i];
    auto& n = catalog_.nodes[m.node];
    auto& state = node_states_[m.node];
    auto& row = rows[i];
    row.member = m;
    row.link = j.links[m.node];
    row.elements = n.elements;
    row.composition_version = state.composition_version;
    row.supported = state.supported;
    row.address = n.address;
    row.element_count = n.element_count;
  }
  const auto journal = j.journal;
  const auto revision = j.revision;
  const auto side = j.side;
  const int scan_step = j.scanning() ? int(j.step) : -1;
  const auto retries = j.retries;
  const bool busy = j.busy(), failed = j.failed, retry = fresh(j);
  lock.unlock();
  httpd_resp_set_type(raw, "application/json; charset=utf-8");
  httpd_resp_set_hdr(raw, "Cache-Control", "no-store");
  auto& out = defs->writer;
  auto field = [&](const char* key, int64_t v) {
    out += ",\"";
    out += key;
    if (v < 0) out.signed_number("\":", v);
    else out.number("\":", v);
  };
  auto list = [&](const char* key, const List& l) {
    out += ",\"";
    out += key;
    out += "\":";
    if (l.count < 0) {
      out += "null";
      return;
    }
    out += "[";
    for (int k = 0; k < l.count; k++) {
      if (k) out += ",";
      out.number("", l.values[k]);
    }
    out += "]";
  };
  out.number("{\"busy\":", busy);
  field("journalNumber", journal.number);
  field("pendingMask", journal.pending);
  field("failedMask", journal.failed);
  uint32_t retired = 0;
  for (int i = 0; i < 32; ++i)
    if (!defs->scenes[i].number && defs->scenes[i].name[0]) retired |= 1u << i;
  field("retired", retired);
  field("revision", revision);
  field("failed", failed);
  field("retry", retry);
  field("side", side);
  field("scanStep", scan_step);
  field("scanSteps", int(OUTPUT) + 1);
  field("retries", retries);
  out += ",\"groups\":[";
  for (int i = 0; i < 16; i++) {
    auto& g = defs->groups[i];
    if (i) out += ",";
    out += "[\"";
    out.escaped(g.name);
    out.number("\",", g.address);
    out += ",\"";
    for (auto r : g.roles) out += "0123456789abcdef"[r & 15];
    out += "\"]";
  }
  out += "],\"definitions\":[";
  bool comma = false;
  for (auto& s : defs->scenes)
    if (s.number && &s != &defs->scenes[32]) {
      if (comma) out += ",";
      comma = true;
      out.number("[", &s - defs->scenes.data());
      out += ",\"";
      out.escaped(s.name);
      out.number("\",", s.number);
      out.number(",", s.targets);
      out.number(",", s.owned);
      out += "]";
    }
  out += "],\"members\":[";
  for (size_t i = 0; i < count; i++) {
    auto& n = rows[i];
    auto& m = n.member;
    if (i) out += ",";
    out.number("{\"address\":", n.address);
    field("verified", m.identity);
    field("vid", m.identity ? n.composition_version : 0);
    field("functions", n.supported);
    field("sensor", m.sensor == 255 ? -1 : n.address + m.sensor);
    field("motionSeen", m.sensor_seen);
    field("publication", m.pub_known ? m.pub.address : -1);
    field("id", m.node);
    field("setup", m.setup);
    field("timeBound", m.bindings[0]);
    field("timeSetupBound", m.bindings[1]);
    field("schedulerBound", m.bindings[2]);
    field("schedulerSetupBound", m.bindings[3]);
    field("full", m.full);
    field("brightness", m.level);
    field("result", m.result);
    list("dim", m.dim_sub);
    list("receiver", m.scene_sub);
    field("current", m.current);
    field("target", m.target);
    field("mode", m.mode);
    field("occupancy", m.om);
    field("output", m.on);
    field("rssi", m.rssi);
    field("ms", m.rtt);
    auto& link = n.link;
    field("seen", link.seen);
    field("fresh", link.seen && millis() - link.seen < 300000);
    field("loss", link.failures);
    field("replies", link.replies);
    field("deadline", link.deadline());
    field("timeouts", m.timeouts);
    field("errors", m.errors);
    list("lc", m.lc_sub);
    list("on", m.on_sub);
    list("scenes", m.scenes);
    out += ",\"elements\":[";
    for (int k = 0; k < n.element_count; k++) {
      if (k) out += ",";
      out.number("[", n.elements[k].capabilities);
      out.number(",", n.elements[k].sensor_group);
      out.number(",", m.caps[k]);
      out += "]";
    }
    out += "]}";
  }
  out += "]}";
  out.finish();
}
}  // namespace esphome::steinel_mesh
