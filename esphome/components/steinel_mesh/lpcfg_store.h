#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <nvs.h>

namespace esphome::steinel_mesh {

// Single writer, externally serialized. Activation only selects an opaque
// backup. It never restores a sender, sequence counter or replay state.
class LpcfgStore {
 public:
  static constexpr size_t BLOCK = 512;
  static constexpr size_t MAX_BYTES = 4 * 1024 * 1024;
  enum class Phase { IDLE, RECEIVING, COMPLETE, VALIDATED, ERROR };

  LpcfgStore() = default;
  LpcfgStore(const LpcfgStore &) = delete;
  LpcfgStore &operator=(const LpcfgStore &) = delete;
  ~LpcfgStore() { if (opened_) nvs_close(handle_); }

  bool open() {
    if (opened_ || nvs_open("lpcfg_v1", NVS_READWRITE, &handle_) != ESP_OK) return false;
    opened_ = true;
    const auto rc = nvs_get_u32(handle_, "active", &active_);
    ready_ = rc == ESP_ERR_NVS_NOT_FOUND || (rc == ESP_OK && valid_length(active_ >> 1));
    return ready_;
  }

  // Only a missing pairing record permits the legacy, configured path.
  // Never recover a sender address, sequence or replay state from this record.
  struct Binding {
    std::array<uint8_t, 16> key{}, network{};
    bool paired{};
  };
  bool binding(const uint8_t *device, bool configured, const std::array<uint8_t, 16> &mesh,
               const std::array<uint8_t, 16> &app, Binding &out) const {
    out = {};
    if (!ready_ || !device) return false;
    uint8_t record[42]{};
    size_t size = sizeof(record);
    const auto rc = nvs_get_blob(handle_, "pair_v1", record, &size);
    if (rc == ESP_ERR_NVS_NOT_FOUND) {
      if (!configured) return false;
      out = {app, mesh, false};
      return true;
    }
    if (rc != ESP_OK || size != sizeof(record) || std::memcmp(record, "LPP1", 4) ||
        std::memcmp(record + 4, device, 6)) return false;
    Binding next;
    std::memcpy(next.network.data(), record + 10, 16);
    std::memcpy(next.key.data(), record + 26, 16);
    const std::array<uint8_t, 16> empty{};
    if (next.network == empty || next.key == empty || (configured && next.network != mesh)) return false;
    next.paired = true;
    out = next;
    return true;
  }

  bool ready() const { return ready_; }
  bool header(uint8_t *out) {
    if (!ready_ || !size() || phase_ == Phase::RECEIVING) return false;
    char key[12];
    block_key(key, active_, 0);
    size_t n = BLOCK;
    if (nvs_get_blob(handle_, key, buffer_.data(), &n) != ESP_OK || n != std::min(size(), BLOCK))
      return false;
    std::memcpy(out, buffer_.data(), 32);
    return true;
  }
  size_t size() const { return active_ >> 1; }
  Phase phase() const { return phase_; }
  size_t received() const { return received_; }

  size_t capacity() const {
    nvs_stats_t stats{};
    if (!ready_ || nvs_get_stats(nullptr, &stats) != ESP_OK || stats.free_entries <= 128) return 0;
    // Keep a spare page. Each blob uses data entries, a header and an index.
    return std::min(MAX_BYTES, (stats.free_entries - 128) / (BLOCK / 32 + 3) * BLOCK);
  }

  void discard() {
    phase_ = Phase::IDLE;
    received_ = total_ = 0;
  }

  bool begin(size_t total) {
    if (phase_ != Phase::IDLE || !valid_length(total) || total > capacity()) return false;
    total_ = total;
    received_ = 0;
    phase_ = Phase::RECEIVING;
    return true;
  }

  bool append(size_t offset, const uint8_t *data, size_t length) {
    if (phase_ != Phase::RECEIVING || offset != received_ || !data || !length || length > total_ - received_)
      return fail();
    while (length) {
      size_t used = received_ % BLOCK;
      size_t take = std::min(length, BLOCK - used);
      std::memcpy(buffer_.data() + used, data, take);
      data += take;
      received_ += take;
      length -= take;
      if (used + take == BLOCK || received_ == total_) {
        char key[12];
        block_key(key, active_ ^ 1, (received_ - 1) / BLOCK);
        if (nvs_set_blob(handle_, key, buffer_.data(), used + take) != ESP_OK ||
            nvs_commit(handle_) != ESP_OK) return fail();
      }
    }
    if (received_ == total_) phase_ = Phase::COMPLETE;
    return true;
  }

  // Verifier must authenticate the complete stored file and enforce the
  // expected network and revision before returning true from finish().
  template<class Verifier> bool validate(Verifier &verifier) {
    if (phase_ != Phase::COMPLETE) return fail();
    if (!stream(active_ ^ 1, total_, [&](const uint8_t *bytes, size_t len, size_t offset) {
          if (!offset && (std::memcmp(bytes, "LPCF\x01\x00", 6) ||
                          (bytes[6] != 1 && bytes[6] != 2) || bytes[7])) return false;
          return verifier.update(bytes, len);
        }) || !verifier.finish()) return fail();
    phase_ = Phase::VALIDATED;
    return true;
  }

  bool commit() {
    if (!ready_ || phase_ != Phase::VALIDATED) return false;
    const uint32_t next = (uint32_t(total_) << 1) | ((active_ ^ 1) & 1);
    uint32_t check{};
    if (nvs_set_u32(handle_, "active", next) != ESP_OK || nvs_commit(handle_) != ESP_OK ||
        nvs_get_u32(handle_, "active", &check) != ESP_OK || check != next) {
      ready_ = false;  // uncertain commit, reopen before any further writes
      return fail();
    }
    active_ = next;
    discard();
    return true;
  }

  const char *area_key(bool pending = false) const {
    return ((active_ & 1) != 0) != pending ? "areas_b" : "areas_a";
  }
  template<class Sink> bool export_to(Sink sink, bool pending = false) {
    if (pending) return ready_ && phase_ == Phase::VALIDATED && stream(active_ ^ 1, total_, sink);
    if (!ready_ || !size() || phase_ == Phase::RECEIVING) return false;
    return stream(active_, size(), sink);
  }

 private:
  static bool valid_length(size_t n) { return n > 60 + 16 && n <= MAX_BYTES; }
  static void block_key(char (&key)[12], uint32_t slot, size_t block) {
    std::snprintf(key, sizeof(key), "%c%04x", slot & 1 ? 'b' : 'a', unsigned(block));
  }
  bool fail() { phase_ = Phase::ERROR; return false; }
  template<class Sink> bool stream(uint32_t slot, size_t total, Sink sink) {
    for (size_t pos = 0; pos < total; pos += BLOCK) {
      char key[12];
      block_key(key, slot, pos / BLOCK);
      size_t n = BLOCK;
      if (nvs_get_blob(handle_, key, buffer_.data(), &n) != ESP_OK ||
          n != std::min(total - pos, BLOCK) || !sink(buffer_.data(), n, pos)) return false;
    }
    return true;
  }
  bool opened_{}, ready_{};
  nvs_handle_t handle_{};
  Phase phase_{Phase::IDLE};
  uint32_t active_{};
  size_t received_{}, total_{};
  std::array<uint8_t, BLOCK> buffer_{};
};
}  // namespace esphome::steinel_mesh
