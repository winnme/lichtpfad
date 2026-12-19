#include <memory>

#include "archive.h"
#include "esp_random.h"
#include "steinel_mesh.h"
#include "status_json.h"

namespace esphome::steinel_mesh {
void SteinelMesh::handle_backup_(AsyncWebServerRequest* request) {
  using namespace groups;
  using std::to_string;
  std::unique_lock<std::mutex> lock(node_mutex_);
  auto number = [&](const char* key, uint32_t& x) {
    auto arg = request->arg(key);
    return protocol::decimal_u32(arg.data(), arg.size(), 0, UINT32_MAX, x);
  };
  uint32_t page = 0;
  bool writing = request->method() == HTTP_POST;
  std::string out = "{\"version\":1,\"records\":[";
  auto run = [&]() {
    if (!catalog_valid_ || reboot_pending_.load() || cloud_busy_.load() || editor_.busy()) return 409;
    if (!number("page", page) || page > 1360) return 400;
    std::unique_ptr<Identity> identity(new (std::nothrow) Identity(catalog_, config_.app_key_index));
    if (!identity) return 503;
    auto& id = *identity;
    Archive a;
    a.reading = writing;
    if (writing) {
      a.bytes = request->arg("data");
      uint32_t crc;
      if (a.bytes.size() > 256 || !number("crc", crc) || crc != Archive::checksum(a.bytes)) return 400;
    }
    a.header(id, page);
    if (!a.valid) return 409;
    auto emit = [&](int index, const Archive& rec) {
      if (out.back() != '[') out += ",";
      out +=
          "[" + to_string(index) + ",\"" + rec.bytes + "\"," + to_string(Archive::checksum(rec.bytes)) + "]";
    };
    bool preview = request->arg("preview") == "1";
    auto approve = [&]() {
      if (!a.complete()) return false;
      std::string spec = "backup" + a.bytes + ":" + to_string(editor_.revision);
      if (preview) {
        preview_ = spec;
        token_ = esp_random() | 1;
        return false;
      }
      uint32_t confirm;
      bool ok = number("confirm", confirm) && token_ && token_ == confirm && preview_ == spec;
      token_ = 0;
      if (ok) editor_.revision = esp_random() | 1;
      return ok;
    };
    auto save = [&](uint32_t key, auto& old, auto& next) {
      if (!a.complete()) return 400;
      if (!writing) {
        emit(page, a);
        return 200;
      }
      if (!approve()) return preview ? 202 : 409;
      if (!record_(key ^ 0x08000000, old, true) || !record_(key, next, true)) return record_error_ ? record_error_ : 507;
      old = next;
      return 200;
    };
    if (page < 16) {
      auto& old = groups_[page];
      if (!writing && !old.address) return 200;
      Group g = writing ? Group{} : old;
      a.group(g);
      if (writing) {
        if ((old.address && old.address != g.address) || (!old.address && old.name[0])) return 409;
        for (auto& other : groups_)
          if (&other != &old && other.address == g.address) return 409;
      } else {
        if (!a.complete()) return 400;
        std::unique_ptr<Backup[]> snapshot(new (std::nothrow) Backup[80]{});
        if (!snapshot) return 503;
        for (int i = 0; i < id.count; ++i)
          for (int step = PUB; step <= SCENE_SUB; ++step) {
            auto& b = snapshot[i * 5 + step - PUB];
            if (backup_(g.address, a.order[i], Step(step), b, false) && b.direction) {
              Archive check;
              check.recovery(g.address, b);
              if (!check.complete()) return 409;
            } else if (record_error_) return record_error_;
          }
        lock.unlock();
        auto* raw = static_cast<httpd_req_t*>(*request);
        httpd_resp_set_type(raw, "application/json; charset=utf-8");
        httpd_resp_set_hdr(raw, "Cache-Control", "no-store");
        StatusJsonWriter stream(raw);
        stream.append(out);
        auto send = [&](int key, const Archive& rec) {
          stream.number("[", key);
          stream.append(",\"");
          stream.append(rec.bytes);
          stream.number("\",", Archive::checksum(rec.bytes));
          return stream.append("]");
        };
        for (int i = 0; i < id.count * 5; ++i) {
          auto& b = snapshot[i];
          if (!b.direction) continue;
          int key = 81 + page * 80 + i;
          Archive rec;
          rec.header(id, key);
          rec.recovery(g.address, b);
          if (!send(key, rec) || !stream.append(",")) return 0;
        }
        send(page, a);
        stream.append("]}");
        stream.finish();
        return 0;
      }
      return save(0x47220000 + page, old, g);
    }
    if (page < 48) {
      auto& old = scenes_[page - 16];
      if (!writing && !old.number) return 200;
      Scene s = writing ? Scene{} : old;
      a.scene(s);
      if (writing) {
        if ((old.number && old.number != s.number) || (!old.number && old.name[0]) ||
            (old.owned & ~s.targets))
          return 409;
        for (auto& other : scenes_)
          if (&other != &old && other.number == s.number && (other.targets & s.targets)) return 409;
        s.owned = old.owned & s.targets;
      }
      return save(0x53220000 + page - 16, old, s);
    }
    if (page < 80) {
      auto& old = schedules_[page - 48];
      if (!writing && !old.name[0]) return 200;
      Schedule s = writing ? Schedule{} : old;
      a.schedule(s);
      int result = save(0x54230000 + page - 48, old, s);
      if (writing && result == 200) due_[page - 48] = 0;
      return result;
    }
    if (page == 80) {
      uint16_t selected = 0;
      for (int i = 0; i < id.count; ++i)
        if (catalog_.nodes[i].selected) selected |= 1u << i;
      uint16_t previous = selected;
      a.mask(selected);
      if (!a.complete()) return 400;
      if (!writing) {
        emit(page, a);
        return 200;
      }
      if (!approve()) return preview ? 202 : 409;
      if (previous == selected) return 200;
      std::unique_ptr<protocol::Catalog> next(new (std::nothrow) protocol::Catalog(catalog_));
      if (!next) return 503;
      for (int i = 0; i < id.count; ++i) next->nodes[i].selected = selected & (1u << i);
      if (!selected || !record_(0x57230000, previous, true) || !save_catalog_(*next)) return 409;
      reboot_at_ = millis() + 2000;
      reboot_pending_.store(true);
      return 200;
    }
    if (!writing) return 400;
    int slot = (page - 81) / 80, sorted = ((page - 81) % 80) / 5;
    if (sorted >= id.count) return 400;
    auto step = Step(PUB + (page - 81) % 5);
    int node = a.order[sorted];
    uint16_t address = 0;
    Backup b{}, old{};
    a.recovery(address, b);
    if (!a.complete() || b.element >= catalog_.nodes[node].element_count ||
        (step == PUB && b.original.address && b.original.index != id.app) ||
        (groups_[slot].address && groups_[slot].address != address))
      return 400;
    backup_(address, node, step, old, false);
    if (record_error_) return record_error_;
    if (!preview && groups_[slot].address != address) return 409;
    return save(0x62000000u | (uint32_t(address) << 8) | (node << 4) | step, old, b);
  };
  int status = run();
  if (!status) return;  // Already streamed after unlocking.
  if (status == 202)
    out = "{\"token\":" + to_string(token_) + "}";
  else
    out += "]}";
  lock.unlock();
  send_json_(request, status == 202 ? 200 : status, out);
}
}  // namespace esphome::steinel_mesh
