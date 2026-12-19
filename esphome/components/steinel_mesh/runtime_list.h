#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdlib>
#include <span>

namespace esphome::steinel_mesh {
// Per-type, append-only registry. The original code-generated list stays in flash
// until the first Mesh entry is registered at startup. No reallocation afterwards.
template<class T, size_t StaticCount, size_t Extra> class RuntimeList {
 public:
  static void append(T *const *initial, T *entry) {
    if (size_ >= StaticCount + Extra) std::abort();
    if (!items_) {
      items_ = new T *[StaticCount + Extra];
      if constexpr (StaticCount) std::copy_n(initial, StaticCount, items_);
    }
    items_[size_++] = entry;
  }
  static std::span<T *const> view(T *const *initial) {
    return {items_ ? items_ : initial, size_};
  }
 private:
  inline static T **items_{};
  inline static size_t size_{StaticCount};
};
}  // namespace esphome::steinel_mesh
