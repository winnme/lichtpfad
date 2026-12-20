#pragma once
#include <map>
#include <string>
#include <vector>

using nvs_handle_t = int;
struct nvs_stats_t { size_t free_entries; };
constexpr int ESP_OK = 0, NVS_READWRITE = 1, ESP_ERR_NVS_NOT_FOUND = 2;
static std::map<std::string, std::vector<uint8_t>> flash;
static size_t available = 4096;
static bool fail_commit = false;
static int nvs_open(const char *, int, int *out) { *out = 1; return ESP_OK; }
static void nvs_close(int) {}
static int nvs_commit(int) { return fail_commit ? -1 : ESP_OK; }
static int nvs_get_stats(const char *, nvs_stats_t *s) { s->free_entries = available; return ESP_OK; }
static int nvs_set_blob(int, const char *key, const void *data, size_t n) {
  auto p = static_cast<const uint8_t *>(data);
  flash[key].assign(p, p + n);
  return ESP_OK;
}
static int nvs_get_blob(int, const char *key, void *data, size_t *n) {
  if (!flash.count(key)) return ESP_ERR_NVS_NOT_FOUND;
  auto &v = flash.at(key);
  if (v.size() > *n) return -1;
  *n = v.size();
  std::memcpy(data, v.data(), *n);
  return ESP_OK;
}
static int nvs_get_u32(int h, const char *key, uint32_t *value) {
  size_t n = sizeof(*value);
  return nvs_get_blob(h, key, value, &n);
}
static int nvs_set_u32(int h, const char *key, uint32_t value) {
  return nvs_set_blob(h, key, &value, sizeof(value));
}
