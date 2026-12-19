#include "esphome/core/defines.h"
#include "esp_random.h"
#include "esphome/components/time/posix_tz.h"
#include "steinel_mesh.h"

namespace esphome::steinel_mesh {
namespace {
bool local_clock(time_t t, tm& wall) { return time::epoch_to_local_tm(t, time::get_global_tz(), &wall); }
constexpr uint32_t KEY = 0x54230000;
std::string describe(const Schedule& s) {
  std::string out = "[\"" + std::string(s.name) + "\"";
  for (int v : std::initializer_list<int>{s.enabled, s.days, s.kind, s.slot, s.action, s.solar, s.minute,
                                          s.brightness, s.offset, s.latitude, s.longitude})
    out += "," + std::to_string(v);
  return out + "]";
}
}  // namespace

bool SteinelMesh::group_control(uint8_t slot, int action, uint16_t level) {
  std::lock_guard<std::mutex> lock(node_mutex_);
  auto& j = editor_;
  if (slot >= 16 || j.busy() || !mesh_ready_.load() || reboot_pending_.load()) return false;
  j.slot = slot;
  if (action != 3) return group_mode_(action);
  auto mask = groups_[slot].lights();
  if (!mask || !level) return false;
  for (auto& m : j.members)
    if (m.identity && m.level >= 0 && node_states_[m.node].was_available) mask &= ~(1u << m.node);
  if (mask) return false;
  j.action = groups::DIM;
  j.value = level;
  j.targets = groups_[slot].lights();
  j.failed = false;
  j.side = 0;
  for (auto& m : j.members) m.result = -1;
  advance_target_();
  return true;
}

std::string SteinelMesh::schedule_status() {
  std::lock_guard<std::mutex> lock(node_mutex_);
  uint32_t next = 0;
  int enabled = 0;
  for (int i = 0; i < 32; ++i) {
    enabled += schedules_[i].enabled;
    if (due_[i] && (!next || next > due_[i])) next = due_[i];
  }
  std::string status = std::to_string(enabled) + " / 32 · ";
  if (!synced_.load()) return status + "SNTP ?";
  tm local{};
  if (!next || !local_clock(next, local)) return status + "—";
  char stamp[24]{};
  strftime(stamp, sizeof(stamp), "%Y-%m-%d %H:%M", &local);
  return status + stamp;
}

void SteinelMesh::schedules_tick_(uint32_t now) {
  if (now - tick_ < 1000 || !synced_.load()) return;
  tick_ = now;
  uint32_t epoch = ::time(nullptr);
  if (epoch < 1704067200) return;
  uint32_t minute = epoch / 60;
  std::unique_lock<std::mutex> lock(node_mutex_);
  if (last_minute_ == minute && !waiting_schedule_) return;
  waiting_schedule_ = false;
  // First valid tick only arms future events, including after a reboot.
  bool armed = last_minute_ != 0;
  last_minute_ = minute;
  for (int i = 0; i < 32; ++i) {
    auto& s = schedules_[i];
    if (!s.enabled || !s.valid() || (!s.kind && s.slot >= catalog_.count)) continue;
    if (armed && due_[i] / 60 == minute && due_[i] > s.last) {
      // Serialize simultaneous group and scene jobs inside their scheduled minute.
      if (s.kind && editor_.busy() && epoch % 60 < 59) {
        waiting_schedule_ = true;
        continue;
      }
      auto entry = s;
      entry.last = due_[i];
      entry.result = -1;
      if (!record_(KEY + i, entry, true)) {
        due_[i] = 0;
        continue;
      }
      s = entry;
      bool ok = false;
      if (s.kind == 2) {
        ok = run_scene_(s.slot, groups::RECALL, scenes_[s.slot].targets);
      } else {
        uint16_t address = s.kind ? 0 : catalog_.nodes[s.slot].address;
        lock.unlock();
        uint16_t level = uint32_t(entry.brightness) * 65535 / 100;
        ok = entry.kind ? group_control(entry.slot, entry.action, level)
                        : queue_node_command(address,
                                             entry.action == 0   ? NodeCommand::AUTO
                                             : entry.action == 3 ? NodeCommand::BRIGHTNESS
                                                                 : NodeCommand::ONOFF,
                                             entry.action == 3 ? level : entry.action != 2);
        lock.lock();
      }
      if (s.last == entry.last) {
        s.result = ok ? 1 : -1;
        record_(KEY + i, s, true);
      }
    }
    if (due_[i] <= epoch) due_[i] = s.next(epoch, local_clock);
  }
}

void SteinelMesh::handle_schedules_(AsyncWebServerRequest* request) {
  using std::to_string;
  std::unique_lock<std::mutex> lock(node_mutex_);
  if (request->method() == HTTP_POST) {
    auto number = [&](const char* key, uint32_t max = UINT32_MAX) {
      std::string v = request->arg(key).c_str();
      uint32_t x;
      return protocol::decimal_u32(v.data(), v.size(), 0, max, x) ? x : UINT32_MAX;
    };
    auto index = number("index", 31);
    auto apply = [&]() {
      if (!catalog_valid_ || reboot_pending_.load() || index > 31) return 400;
      auto& old = schedules_[index];
      Schedule s{};
      if (number("remove", 1) != 1) {
        std::string name = request->arg("name").c_str();
        if (name.empty() || name.size() > 32) return 400;
        for (unsigned char c : name)
          if (c < 32 || c == '"' || c == '\\') return 400;
        strcpy(s.name, name.c_str());
        auto lat = number("lat", 180000), lon = number("lon", 360000), off = number("offset", 720);
        if (lat > 180000 || lon > 360000 || off > 720) return 400;
        s.latitude = int(lat) - 90000;
        s.longitude = int(lon) - 180000;
        s.offset = int(off) - 360;
        s.days = number("days", 127);
        s.kind = number("kind", 2);
        s.slot = number("slot", 31);
        s.enabled = number("enabled", 1);
        s.action = number("action", 4);
        s.minute = number("minute", 1439);
        s.solar = number("solar", 2);
        s.brightness = number("brightness", 100);
        if (!s.valid() || (s.kind == 0 && (s.slot >= catalog_.count || !catalog_.nodes[s.slot].selected)) ||
            (s.kind == 1 && !groups_[s.slot].lights()) || (s.kind == 2 && !scenes_[s.slot].targets))
          return 400;
        s.last = old.last;
      }
      std::string spec = "time" + to_string(index) + describe(old) + describe(s);
      if (number("preview") == 1) {
        preview_ = spec;
        token_ = esp_random() | 1;
        return 202;
      }
      bool confirmed = token_ && token_ == number("confirm") && preview_ == spec;
      token_ = 0;
      if (!confirmed) return 409;
      if (!record_(KEY + 32 + index, old, true) || !record_(KEY + index, s, true)) return record_error_ ? record_error_ : 507;
      old = s;
      due_[index] = synced_.load() ? s.next(::time(nullptr), local_clock) : 0;
      return 200;
    };
    int status = apply();
    auto token = token_;
    lock.unlock();
    return send_json_(request, status == 202 ? 200 : status,
                      status == 202 ? "{\"token\":" + to_string(token) + "}" : "{}");
  }
  std::string out = "{\"synced\":" + to_string(synced_.load()) + ",\"items\":[";
  for (int i = 0; i < 32; ++i) {
    auto& s = schedules_[i];
    if (!s.name[0]) continue;
    if (out.back() != '[') out += ",";
    out += "[" + to_string(i) + "," + describe(s) + "," + to_string(due_[i]) + "," + to_string(s.last) + "," +
           to_string(s.result) + "]";
  }
  lock.unlock();
  send_json_(request, 200, out + "]}");
}
}  // namespace esphome::steinel_mesh
