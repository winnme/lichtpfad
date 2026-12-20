#pragma once

#include <array>
#include <cstdint>
#include <cstring>
#include <nvs.h>

namespace esphome::steinel_mesh {

// The sequence belongs to the device and network, independently of archive
// revisions. NVS replaces one blob atomically. No keys or runtime samples.
struct ConfigChanges {
  using Id = std::array<uint8_t, 16>;
  struct Change {
    Id uuid{};
    uint32_t before{}, actual{};
    uint16_t address{};
    uint8_t field{};
    uint8_t reserved{};
  };
  static constexpr size_t LIMIT = 16;
  Id network{};
  uint32_t sequence{};
  uint32_t magic{0x31434C50};
  std::array<Change, LIMIT> events{};

  bool load(nvs_handle_t handle, const Id &mesh) {
    size_t size = sizeof(*this);
    const auto rc = nvs_get_blob(handle, "changes", this, &size);
    if (rc != ESP_ERR_NVS_NOT_FOUND && (rc != ESP_OK || size != sizeof(*this) || magic != 0x31434C50))
      return false;
    if (rc == ESP_ERR_NVS_NOT_FOUND || network != mesh) {
      network = mesh;
      sequence = 0;
      events.fill({});
    }
    return true;
  }

  bool append(nvs_handle_t handle, const Change &c) {
    if (sequence == UINT32_MAX || (c.field != 3 && c.field != 4) ||
        c.actual >= 0xFFFFFF || c.before > 0xFFFFFF || c.before == c.actual ||
        !c.address || c.address >= 0x8000 || c.uuid == Id{}) return false;
    events[sequence % LIMIT] = c;
    ++sequence;
    return nvs_set_blob(handle, "changes", this, sizeof(*this)) == ESP_OK && nvs_commit(handle) == ESP_OK;
  }
};
static_assert(sizeof(ConfigChanges) <= 512);

}  // namespace esphome::steinel_mesh
