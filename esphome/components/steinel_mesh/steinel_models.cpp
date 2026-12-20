#include "steinel_mesh.h"
#include "esphome/core/hal.h"
#include "esp_random.h"

namespace esphome::steinel_mesh {
namespace {
using Job = protocol::ModelJob;
struct ModelSpec {
  const char *name;
  uint8_t client;
  uint32_t get, set, status;
};
constexpr ModelSpec specs[] = {
    {"ctl", 0, ESP_BLE_MESH_MODEL_OP_LIGHT_CTL_GET, ESP_BLE_MESH_MODEL_OP_LIGHT_CTL_SET, ESP_BLE_MESH_MODEL_OP_LIGHT_CTL_STATUS},
    {"hsl", 1, ESP_BLE_MESH_MODEL_OP_LIGHT_HSL_GET, ESP_BLE_MESH_MODEL_OP_LIGHT_HSL_SET, ESP_BLE_MESH_MODEL_OP_LIGHT_HSL_STATUS},
    {"time", 2, ESP_BLE_MESH_MODEL_OP_TIME_GET, ESP_BLE_MESH_MODEL_OP_TIME_SET, ESP_BLE_MESH_MODEL_OP_TIME_STATUS},
    {"slot", 3, ESP_BLE_MESH_MODEL_OP_SCHEDULER_ACT_GET, ESP_BLE_MESH_MODEL_OP_SCHEDULER_ACT_SET, ESP_BLE_MESH_MODEL_OP_SCHEDULER_ACT_STATUS},
    {"register", 3, ESP_BLE_MESH_MODEL_OP_SCHEDULER_GET, 0, ESP_BLE_MESH_MODEL_OP_SCHEDULER_STATUS},
};
static_assert(sizeof(specs)/sizeof(*specs) == Job::COUNT);

void append_values(std::string &out, const Job::Values &values, size_t count) {
  out += '[';
  for (size_t i = 0; i < count; ++i) {
    if (i) out += ',';
    out += std::to_string(values[i]);
  }
  out += ']';
}
}  // namespace

bool SteinelMesh::model_available_(const Job &job, bool write, uint32_t now) {
  if (!mesh_ready_.load() || reboot_pending_.load() || !catalog_valid_ ||
      !(model_ready_.load() & (1U << specs[job.kind].client))) return false;
  const auto required = Job::required(job.kind, write);
  for (size_t i = 0; i < catalog_.count; ++i) {
    const auto &node = catalog_.nodes[i];
    const auto &state = node_states_[i];
    if (!node.selected || !state.composition_matches || !state.models || !state.last_seen ||
        now - state.last_seen >= state.stale_after || job.address < node.address ||
        job.address >= node.address + node.element_count) continue;
    const auto &element = node.elements[job.address - node.address];
    if (element.app_key != config_.app_key_index || (element.capabilities & required) != required) return false;
    uint16_t live = 0;
    state.models->visit([&](uint8_t index, uint16_t cid, uint16_t mid) {
      if (cid == 0xFFFF && node.address + index == job.address) live |= protocol::binding_capability(mid);
    });
    return (live & required) == required;
  }
  return false;
}

void SteinelMesh::model_api_(AsyncWebServerRequest *request) {
  const bool post = request->method() == HTTP_POST;
  auto number = [&](const char *name, uint32_t min, uint32_t max, uint32_t &value) {
    auto arg = request->arg(name);
    return protocol::decimal_u32(arg.data(), arg.size(), min, max, value);
  };
  Job next;
  uint32_t proof = 0;
  bool write = false;
  if (post) {
    const std::string kind = request->arg("model").c_str();
    const std::string action = request->arg("action").c_str();
    write = action == "apply";
    unsigned k = 0;
    while (k < Job::COUNT && kind != specs[k].name) ++k;
    uint32_t address{}, slot{};
    if (k == Job::COUNT || (!write && action != "read") || !number("address", 1, 0x7FFF, address) ||
        (k == Job::SLOT && !number("slot", 0, 15, slot))) return send_json_(request, 400, "{}");
    next.kind = Job::Kind(k);
    next.address = address;
    next.slot = slot;
    next.phase = Job::READ;
    if (write) {
      if (!number("confirm", 1, UINT32_MAX, proof) || !specs[k].set) return send_json_(request, 400, "{}");
      const size_t count = Job::width(next.kind);
      for (size_t i = 0; i < count; ++i) {
        char key[5];
        std::snprintf(key, sizeof(key), "v%u", unsigned(i));
        if (!number(key, 0, UINT32_MAX, next.desired[i])) return send_json_(request, 400, "{}");
      }
      if (!Job::valid(next.kind, next.desired)) return send_json_(request, 400, "{}");
    }
  }
  int code = 200;
  {
    std::lock_guard<std::mutex> lock(node_mutex_);
    auto &j = model_job_;
    const auto now = millis();
    if (post) {
      code = 202;
      if (j.busy() || (!write && j.token && now - j.since < 1500)) code = 429;
      else if (!model_available_(next, write, now)) code = 409;
      else if (write) {
        if (j.address != next.address || j.kind != next.kind || j.slot != next.slot ||
            (j.kind == Job::SLOT && (!(config_.flags & FLAG_LOCAL) ||
             (next.desired[8] == 2 && catalog_.protected_scene(next.desired[10])))) ||
            !j.apply(now, proof, next.desired)) code = 409;
      } else {
        j = next;
        j.token = esp_random() | 1U;
        j.since = now;
      }
    }
    next = j;
  }
  if (code >= 400) return send_json_(request, code, "{}");
  constexpr const char *names[]{"idle","reading","writing","verifying","ready","confirmed","mismatch","failed"};
  std::string out = "{\"model\":\"" + std::string(specs[next.kind].name) +
      "\",\"address\":" + std::to_string(next.address) + ",\"id\":" + std::to_string(next.token) +
      ",\"state\":\"" + names[next.phase] + "\"";
  if (next.phase == Job::READY || next.phase == Job::SET || next.set_at) {
    out += ",\"before\":";
    append_values(out, next.before, Job::width(next.kind));
  }
  if (next.phase >= Job::READY && next.phase != Job::FAILED) {
    out += ",\"actual\":";
    append_values(out, next.actual, Job::width(next.kind));
  }
  send_json_(request, code, out + "}");
}

void SteinelMesh::advance_model_() {
  Job j;
  {
    std::lock_guard<std::mutex> lock(node_mutex_);
    auto &job = model_job_;
    if (!job.busy()) return;
    // Read both the job and its clock under the same lock as HTTP admission.
    const uint32_t now = millis();
    if (job.sent) {
      if (access_operation_.load() == AccessOperation::MODEL) return;
      job.sent = 0;
      job.phase = job.phase == Job::SET ? Job::VERIFY : Job::FAILED;
      job.since = now;
      return;
    }
    const bool write = job.phase == Job::SET;
    if (now - job.since > 12000 || !model_available_(job, write, now)) {
      job.phase = Job::FAILED;
      return;
    }
    if (node_queue_count_ || node_write_pending_ || editor_.busy() || device_diagnostics_.running ||
        access_operation_.load() != AccessOperation::NONE || (job.phase == Job::VERIFY && now-job.since < 400)) return;
    const auto &spec = specs[job.kind];
    job.opcode = job.needs_delta() ? ESP_BLE_MESH_MODEL_OP_TAI_UTC_DELTA_GET : (write ? spec.set : spec.get);
    job.expected = job.needs_delta() ? ESP_BLE_MESH_MODEL_OP_TAI_UTC_DELTA_STATUS : spec.status;
    if (!begin_access_operation_(AccessOperation::MODEL, job.opcode)) return;
    job.sent = now ? now : 1;
    if (write) {
      if (job.kind == Job::CLOCK) job.desired[0] += (now - job.since) / 1000;
      job.set_at = now;
    }
    j = job;
  }
  esp_ble_mesh_client_common_param_t p{};
  esp_err_t result = ESP_FAIL;
  if (set_common_(p, node_model_(240 + specs[j.kind].client), j.opcode, j.address)) {
    const auto &v = j.desired;
    p.msg_timeout = 2500;
    access_deadline_.store(millis() + p.msg_timeout + 750);
    if (j.kind == Job::CTL || j.kind == Job::HSL) {
      if (j.phase == Job::SET) {
        esp_ble_mesh_light_client_set_state_t set{};
        if (j.kind == Job::CTL) {
          set.ctl_set.ctl_lightness = v[0];
          set.ctl_set.ctl_temperature = v[1];
          set.ctl_set.tid = ++model_tid_;
        } else {
          set.hsl_set.hsl_lightness = v[0];
          set.hsl_set.hsl_hue = v[1];
          set.hsl_set.hsl_saturation = v[2];
          set.hsl_set.tid = ++model_tid_;
        }
        result = esp_ble_mesh_light_client_set_state(&p, &set);
      } else {
        esp_ble_mesh_light_client_get_state_t get{};
        result = esp_ble_mesh_light_client_get_state(&p, &get);
      }
    } else if (j.phase == Job::SET) {
      esp_ble_mesh_time_scene_client_set_state_t set{};
      if (j.kind == Job::CLOCK) {
        auto &t = set.time_set;
        for (int i = 0; i < 4; ++i) t.tai_seconds[i] = v[0] >> (8*i);
        t.time_zone_offset = v[1]; t.tai_utc_delta = v[2]; t.uncertainty = 255;
      } else {
        auto &s = set.scheduler_act_set;
        s.index=v[0]; s.year=v[1]; s.month=v[2]; s.day=v[3]; s.hour=v[4]; s.minute=v[5];
        s.second=v[6]; s.day_of_week=v[7]; s.action=v[8]; s.trans_time=v[9]; s.scene_number=v[10];
      }
      result = esp_ble_mesh_time_scene_client_set_state(&p, &set);
    } else {
      esp_ble_mesh_time_scene_client_get_state_t get{};
      get.scheduler_act_get.index = j.slot;
      result = esp_ble_mesh_time_scene_client_get_state(&p, &get);
    }
  }
  if (!record_access_send_result_(AccessOperation::MODEL, j.opcode, result)) {
    std::lock_guard<std::mutex> lock(node_mutex_);
    model_job_.phase = Job::FAILED;
  }
}

bool SteinelMesh::model_reply_(const esp_ble_mesh_client_common_param_t *p, bool write, const Job::Values &values) {
  std::lock_guard<std::mutex> lock(node_mutex_);
  auto &j = model_job_;
  if (!j.sent || write != (j.phase == Job::SET) || p->opcode != j.opcode || p->ctx.recv_op != j.expected ||
      p->ctx.addr != j.address || p->ctx.app_idx != config_.app_key_index ||
      p->ctx.net_idx != config_.net_key_index || access_operation_.load() != AccessOperation::MODEL) return false;
  j.observe(millis(), values);
  if (!j.sent) complete_access_operation_(p->opcode, true);
  return true;
}
}  // namespace esphome::steinel_mesh
