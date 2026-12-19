#pragma once
#ifdef ESP_PLATFORM
#include "nvs.h"
#endif
#include "group_protocol.h"

namespace esphome::steinel_mesh::groups {
// Caller serializes access with node_mutex_ (or runs during single-threaded setup).
// Each transaction owns one bounded workspace, including legacy read-back space.
struct EditorStore {
  struct Block {
    uint32_t generation{}, catalog{}, key{};
    uint8_t node{}, mask{};
    uint8_t data[64]{};
    uint32_t crc{};
  } block{}, verify{};
  Identity current, stored;
  struct Legacy {
    Identity id;
    uint8_t data[64]{};
  } scratch;
  bool fallback{}, damaged{};
  nvs_handle_t handle;
  char name[16]{};

  EditorStore(nvs_handle_t h, const protocol::Catalog& c, uint16_t app) : current(c, app), handle(h) {}
  ~EditorStore() { nvs_close(handle); }
  void select(char prefix, uint32_t key) {
    snprintf(name, sizeof(name), "%c%08lx", prefix, (unsigned long)key);
  }
  template<class T> int read(T& v) {
    size_t size = sizeof(v);
    auto result = nvs_get_blob(handle, name, &v, &size);
    return result == ESP_OK && size != sizeof(v) ? -1 : result;
  }
  template<class T> bool write(const T& v, T& copy) {
    return nvs_set_blob(handle, name, &v, sizeof(v)) == ESP_OK && nvs_commit(handle) == ESP_OK &&
           read(copy) == ESP_OK && !memcmp(&v, &copy, sizeof(v));
  }
  static uint32_t fingerprint(const Identity& id) { return protocol::crc32(&id, sizeof(id)); }
  bool load(uint32_t key, uint32_t generation) {
    select(generation & 1 ? 'a' : 'b', key);
    if (read(block) != ESP_OK || block.generation != generation || block.key != key ||
        block.crc != protocol::crc32(&block, offsetof(Block, crc))) return false;
    select('i', block.catalog);
    return read(stored) == ESP_OK && stored.count <= 16 && stored.version == current.version &&
           fingerprint(stored) == block.catalog;
  }
  bool publish(uint32_t key, uint32_t generation) {
    select('v', key);
    uint32_t committed;
    return nvs_set_u32(handle, name, generation) == ESP_OK && nvs_commit(handle) == ESP_OK &&
           nvs_get_u32(handle, name, &committed) == ESP_OK && committed == generation;
  }
  // Missing, valid and damaged slots must remain distinguishable during probing.
  int lookup(uint32_t key) {
    select('v', key);
    uint32_t generation{};
    fallback = false;
    int result = nvs_get_u32(handle, name, &generation);
    if (result == ESP_ERR_NVS_NOT_FOUND) return 0;
    if (result != ESP_OK || !generation) return -1;
    if (load(key, generation)) return 1;
    fallback = generation > 1 && load(key, generation - 1);
    return fallback ? 1 : -1;
  }
  bool save(uint32_t key, uint8_t node, uint8_t bit, size_t offset, const void* data, size_t size) {
    // When the active slot failed validation, protect its predecessor before reuse.
    if (fallback && !publish(key, block.generation)) return false;
    auto& check = scratch.id;
    auto catalog = fingerprint(current);
    if (block.generation && stored == current && block.node == node && (block.mask & bit) &&
        !memcmp(block.data + offset, data, size)) return true;
    select('i', catalog);
    int status = read(check);
    if (status == ESP_ERR_NVS_NOT_FOUND) {
      if (!write(current, check)) return false;
    } else if (status != ESP_OK || !(check == current)) return false;
    if (++block.generation == 0) return false;
    block.key = key;
    block.catalog = catalog;
    block.node = node;
    block.mask |= bit;
    memcpy(block.data + offset, data, size);
    block.crc = protocol::crc32(&block, offsetof(Block, crc));
    select(block.generation & 1 ? 'a' : 'b', key);
    if (!write(block, verify)) return false;
    return publish(key, block.generation);
  }
  bool matches(int old, int node) const {
    return stored == current ? old == node : mapped(stored, current, old) == node;
  }
  bool legacy(uint32_t key, bool backup, void* data, size_t size, size_t record_size) {
    const int node = (key >> 4) & 15;
    for (int i = 0; i < (backup ? 16 : 1); ++i) {
      int slot = (node + i) % 16;
      uint32_t candidate = (key & ~0xf0u) | (slot << 4);
      snprintf(name, sizeof(name), "%08lx", (unsigned long)candidate);
      size_t length = record_size;
      int result = nvs_get_blob(handle, name, &scratch, &length);
      if (result == ESP_ERR_NVS_NOT_FOUND) continue;
      if (result != ESP_OK || length != record_size || scratch.id.count > 16) {
        damaged = true;
        return false;
      }
      stored = scratch.id;
      if (backup && !matches(slot, node)) continue;
      memcpy(data, scratch.data, size);
      return true;
    }
    return false;
  }
  bool recovery(uint32_t key, Backup& value, bool writing) {
    static_assert(sizeof(Backup) * 5 <= sizeof(block.data));
    const int node = (key >> 4) & 15, index = int(key & 15) - PUB;
    if (index < 0 || index >= 5 || node >= current.count) return false;
    const uint8_t bit = 1u << index;
    const size_t offset = index * sizeof(Backup);
    uint32_t empty = 0;
    for (int i = 0; i < 16; ++i) {
      uint32_t candidate = (key & ~255u) | (((node + i) % 16) << 4);
      int status = lookup(candidate);
      if (status < 0) { damaged = true; return false; }
      if (!status) {
        if (!empty) empty = candidate;
        continue;
      }
      if (!matches(block.node, node)) continue;
      if (writing) return save(candidate, node, bit, offset, &value, sizeof(value));
      if (!(block.mask & bit)) break;
      memcpy(&value, block.data + offset, sizeof(value));
      return true;
    }
    if (!writing || !empty) return false;
    fallback = false;
    block = {};
    return save(empty, node, bit, offset, &value, sizeof(value));
  }
};
}  // namespace esphome::steinel_mesh::groups
