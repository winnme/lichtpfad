#include "esp_heap_caps.h"
#include "esphome/core/application.h"
#include "esphome/core/device.h"
#include "esphome/core/helpers.h"
#include "steinel_mesh.h"

namespace esphome::steinel_mesh {
namespace {
template <class T>
struct Attached : T {
  void attach(Device* device) { this->set_device_(device); }
};
struct PowerControl : Attached<switch_::Switch> {
  SteinelMesh* gateway{};
  uint8_t slot{};
  void write_state(bool on) override { gateway->group_control(slot, on ? 1 : 2, 0); }
};
struct ModeControl : Attached<select::Select> {
  SteinelMesh* gateway{};
  uint8_t slot{};
  void control(const std::string& value) override {
    if (value == "Auto" || value == "Always On" || value == "Always Off")
      gateway->group_control(slot, value == "Auto" ? 0 : value == "Always On" ? 1 : 2, 0);
  }
};
struct LevelControl : Attached<number::Number> {
  SteinelMesh* gateway{};
  uint8_t slot{};
  void control(float percent) override {
    if (percent >= 1 && percent <= 100) gateway->group_control(slot, 3, uint16_t(percent * 655.35f + 0.5f));
  }
};
using Flag = Attached<binary_sensor::BinarySensor>;
}  // namespace
struct SteinelMesh::GroupEntities {
  Device device;
  PowerControl* power{};
  ModeControl* mode{};
  LevelControl* level{};
  Flag reachable, valid;
  Flag* motion{};
  Attached<text_sensor::TextSensor> sync;
};

void SteinelMesh::setup_group_entities_() {
  setup_areas_();
  for (int slot = 0; slot < 16; ++slot) {
    auto& g = groups_[slot];
    if (!g.address) continue;
    auto* e = group_entities_[slot] = new GroupEntities{};
    uint32_t id = 0x47230000u + slot;
    for (auto byte : catalog_.mesh_uuid) id = (id ^ byte) * 16777619u;
    e->device.set_device_id(id ? id : 1);
    e->device.set_name(g.name);
    App.register_device(&e->device);
    auto flag = [&](Flag& f, const char* name, uint32_t fields = 0) {
      f.attach(&e->device);
      App.register_binary_sensor(&f, name, fnv1_hash(name), fields);
    };
    flag(e->reachable, "Reachable");
    flag(e->valid, "Configuration");
    e->sync.attach(&e->device);
    App.register_text_sensor(&e->sync, "Synchronization", fnv1_hash("Synchronization"), 0);
    bool motion = false, level = g.lights() != 0, mode = level;
    for (int i = 0; i < catalog_.count; ++i) {
      auto& n = catalog_.nodes[i];
      motion |= g.roles[i] & 1;
      if (!(g.roles[i] & 4)) continue;
      level &= protocol::element_with(n, protocol::LIGHTNESS) >= 0;
      mode &= protocol::output_element(n) >= 0 && protocol::element_with(n, protocol::LC) >= 0;
    }
    if (motion) {
      e->motion = new Flag{};
      flag(*e->motion, "Motion", STEINEL_MOTION_FIELDS);
    }
    if (mode) {
      auto* p = e->power = new PowerControl{};
      p->gateway = this;
      p->slot = slot;
      p->attach(&e->device);
      App.register_switch(p, "Light", fnv1_hash("Light"), 0);
      auto* m = e->mode = new ModeControl{};
      m->gateway = this;
      m->slot = slot;
      m->attach(&e->device);
      m->traits.set_options({"Auto", "Always On", "Always Off"});
      App.register_select(m, "Mode", fnv1_hash("Mode"), 0);
    }
    if (level) {
      auto* l = e->level = new LevelControl{};
      l->gateway = this;
      l->slot = slot;
      l->attach(&e->device);
      l->traits.set_min_value(1);
      l->traits.set_max_value(100);
      l->traits.set_step(1);
      App.register_number(l, "Brightness", fnv1_hash("Brightness"), STEINEL_PERCENT_FIELDS);
    }
  }
}

std::string SteinelMesh::radio_status() {
  std::lock_guard<std::mutex> lock(node_mutex_);
  return "Q " + std::to_string(node_queue_count_) + "/16 · T " + std::to_string(mesh_timeouts_.load()) +
         " · RAM " + std::to_string(heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
}

void SteinelMesh::publish_groups_(uint32_t now) {
  if (now - last_group_publish_ < 3000) return;
  last_group_publish_ = now;
  std::lock_guard<std::mutex> lock(node_mutex_);
  publish_areas_(now);
  auto& j = editor_;
  for (int slot = 0; slot < 16; ++slot) {
    auto* e = group_entities_[slot];
    if (!e) continue;
    auto& g = groups_[slot];
    bool available = g.address != 0, valid = available, motion = false, unknown = false;
    int mode = -2, level = -2, output = -2;
    for (int i = 0; i < catalog_.count; ++i) {
      auto role = g.roles[i];
      if (!role) continue;
      auto& s = node_states_[i];
      available &= s.was_available;
      auto it = std::find_if(j.members.begin(), j.members.end(), [i](auto& m) { return m.node == i; });
      if (it == j.members.end() || !it->identity) {
        valid = false;
        continue;
      }
      auto& m = *it;
      if (role & 1) {
        valid &= m.pub_known && m.pub.address == g.address && m.pub.index == config_.app_key_index;
        motion |= s.motion == 1;
        unknown |= s.motion < 0;
      }
      if (role & 2) valid &= m.lc_sub.has(g.address);
      if (role & 8) valid &= m.scene_sub.has(g.address);
      if (role & 4) {
        valid &=
            m.on_sub.has(g.address) &&
            (protocol::element_with(catalog_.nodes[i], protocol::LIGHTNESS) < 0 || m.dim_sub.has(g.address));
        output = output == -2 || output == s.on ? s.on : -1;
        int v = s.automatic == 1 && m.om == 1 ? 0 : s.automatic == 0 && s.on >= 0 ? s.on ? 1 : 2 : -1;
        mode = mode == -2 || mode == v ? v : -1;
        int b = s.brightness_known ? s.brightness : -1;
        level = level == -2 || level == b ? b : -1;
      }
    }
    if (!e->reachable.has_state() || e->reachable.state != available) e->reachable.publish_state(available);
    if (!e->valid.has_state() || e->valid.state != valid) e->valid.publish_state(valid);
    if (e->motion) {
      if (!motion && (unknown || !available))
        e->motion->invalidate_state();
      else
        e->motion->publish_state(motion);
    }
    if (e->power) {
      if (available && valid && output >= 0)
        e->power->publish_state(output);
      else
        e->power->set_has_state(false);
    }
    if (e->mode) {
      if (available && valid && mode >= 0) {
        const char* option = mode == 0 ? "Auto" : mode == 1 ? "Always On" : "Always Off";
        if (!e->mode->has_state() || e->mode->current_option() != option) e->mode->publish_state(option);
      }
      else
        e->mode->set_has_state(false);
    }
    if (e->level) {
      float percent = available && valid && level >= 0 ? level / 655.35f : NAN;
      if (percent != e->level->state && !(std::isnan(percent) && std::isnan(e->level->state)))
        e->level->publish_state(percent);
    }
    const char* status = !available                                           ? "Offline"
                         : !valid                                             ? "Configuration"
                         : j.busy()                                           ? "Pending"
                         : ((e->mode && mode < 0) || (e->level && level < 0)) ? "Mismatch"
                                                                              : "OK";
    if (e->sync.state != status) e->sync.publish_state(status);
  }
  if (!j.busy() && !node_queue_count_ && !j.members.empty() && now - last_scene_poll_ >= 30000) {
    last_scene_poll_ = now;
    auto i = scene_cursor_++ % j.members.size();
    auto& m = j.members[i];
    if (m.identity && node_states_[m.node].was_available &&
        protocol::element_with(catalog_.nodes[m.node], protocol::SCENE) >= 0) {
      j.side = i;
      j.polling = true;
      j.step = groups::SCENE;
    }
  }
}
}  // namespace esphome::steinel_mesh

namespace esphome::steinel_mesh {
struct SteinelMesh::AreaEntities {
  areas::Area area;
  Device device;
  Flag reachable;
  Flag *motion{};
  Attached<sensor::Sensor> *lux{};
  struct Target {
    uint32_t lux;
    uint16_t seconds;
    uint8_t index;
    Target *next;
  };
  Target *targets{};
  Attached<text_sensor::TextSensor> *comparison{};
  AreaEntities *next{};
};

void SteinelMesh::setup_areas_() {
  std::unique_ptr<areas::Plan> plan(new (std::nothrow) areas::Plan{});
  if (!plan || !load_areas_(*plan)) return;
  for (unsigned i = 0; i < plan->count; ++i) {
    auto *e = new AreaEntities{};
    e->next = area_entities_;
    area_entities_ = e;
    e->area = plan->entries[i];
    uint32_t id = 0x4c410000u | e->area.group;
    for (auto byte : catalog_.mesh_uuid) id = (id ^ byte) * 16777619u;
    e->device.set_device_id(id ? id : 1);
    e->device.set_name(e->area.name);
    App.register_device(&e->device);
    e->reachable.attach(&e->device);
    App.register_binary_sensor(&e->reachable, "Reachable", fnv1_hash("Reachable"), 0);
    if (plan->profiles.count) {
      for (unsigned j = 0; j < catalog_.count; ++j) {
        if (!(e->area.members & (1u << j))) continue;
        const auto *r = plan->profiles.find(catalog_.nodes[j].address);
        if (r) e->targets = new AreaEntities::Target{r->lux, r->seconds, uint8_t(j), e->targets};
      }
      e->comparison = new Attached<text_sensor::TextSensor>{};
      e->comparison->attach(&e->device);
      App.register_text_sensor(e->comparison, "Threshold and run time", fnv1_hash("Threshold and run time"), 0);
    }
    if (e->area.motion_group) {
      e->motion = new Flag{};
      e->motion->attach(&e->device);
      App.register_binary_sensor(e->motion, "Motion", fnv1_hash("Motion"), STEINEL_MOTION_FIELDS);
    }
    if (e->area.lux_group) {
      e->lux = new Attached<sensor::Sensor>{};
      e->lux->attach(&e->device);
      App.register_sensor(e->lux, "Illuminance", fnv1_hash("Illuminance"), STEINEL_LUX_FIELDS);
    }
  }
}

void SteinelMesh::publish_areas_(uint32_t now) {
  for (auto *e = area_entities_; e; e = e->next) {
    const auto reading = areas::read(e->area, node_states_, now);
    e->reachable.publish_state(reading.reachable);
    if (e->comparison) {
      auto match = areas::Match::MATCH;
      for (auto *target = e->targets; target; target = target->next)
        match = std::max(match, areas::compare(node_states_[target->index], now, target->lux, target->seconds));
      const char *status = match == areas::Match::MATCH ? "Matched" :
                           match == areas::Match::DIFFERENT ? "Different" : "Unconfirmed";
      if (e->comparison->state != status) e->comparison->publish_state(status);
    }
    if (e->motion) {
      if (!reading.motion && reading.unknown) e->motion->invalidate_state();
      else e->motion->publish_state(reading.motion);
    }
    if (e->lux) {
      const float value = reading.lux == protocol::UNKNOWN_24 ? NAN : reading.lux / 100.0f;
      if (!e->lux->has_state() || (std::isnan(value) ? !std::isnan(e->lux->state) : value != e->lux->state))
        e->lux->publish_state(value);
    }
  }
}
}  // namespace esphome::steinel_mesh
