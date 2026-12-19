#pragma once
#include "mesh_protocol.h"

namespace esphome::steinel_mesh::protocol {
// Parameter order follows the SIG state definitions. No caller-supplied opcodes.
struct ModelJob {
  enum Kind : uint8_t { CTL, HSL, CLOCK, SLOT, REGISTER, COUNT };
  enum Phase : uint8_t { IDLE, READ, SET, VERIFY, READY, CONFIRMED, MISMATCH, FAILED };
  using Values = std::array<uint32_t, 11>;
  Values before{}, desired{}, actual{};
  uint32_t token{}, since{}, sent{}, opcode{}, expected{}, set_at{};
  uint16_t address{};
  uint8_t slot{};
  uint16_t delta{};
  bool have_delta{};
  bool needs_delta() const { return kind == CLOCK && phase != SET && !have_delta; }
  Kind kind{};
  Phase phase{};
  bool busy() const { return phase >= READ && phase <= VERIFY; }
  static constexpr uint16_t required(Kind k, bool write) {
    return k == CTL ? COLOR_CTL : k == HSL ? COLOR_HSL :
        k == CLOCK ? (write ? TIME_SETUP | TIME_SERVER : TIME_SERVER) :
        (write ? SCHEDULER_SETUP | SCHEDULER : SCHEDULER);
  }
  static constexpr size_t width(Kind k) {
    return k == CTL ? 2 : k == HSL ? 3 : k == CLOCK ? 3 : k == SLOT ? 11 : 1;
  }
  static bool valid(Kind k, const Values &v) {
    if (k == CTL) return v[0] <= 65535 && v[1] >= 800 && v[1] <= 20000;
    if (k == HSL) return v[0] <= 65535 && v[1] <= 65535 && v[2] <= 65535;
    if (k == CLOCK) return v[0] && v[0] <= UINT32_MAX-60 && v[1] <= 127 && v[2] <= 0x7FFF;
    if (k != SLOT) return false;
    return v[0] < 16 && v[1] <= 100 && v[2] <= 4095 && v[3] <= 31 &&
        v[4] <= 25 && v[5] <= 63 && v[6] <= 63 && v[7] <= 127 &&
        (v[8] <= 2 || v[8] == 15) && v[9] <= 255 && (v[9] & 63) != 63 &&
        v[10] <= 65535 && (v[8] == 2 ? v[10] != 0 : v[10] == 0);
  }
  bool apply(uint32_t now, uint32_t proof, const Values &v) {
    if (phase != READY || !proof || token != proof || now - since > 60000 ||
        !valid(kind, v) || (kind == SLOT && slot != v[0])) return false;
    desired = v;
    phase = SET;
    since = now;
    return true;
  }
  void observe(uint32_t now, Values v) {
    // IDF 6.1.1 shifts the Time Status delta by 15. Read the dedicated state first.
    if (needs_delta()) {
      delta = v[0];
      have_delta = true;
      sent = 0;
      return;
    }
    if (kind == CLOCK) {
      v[2] = delta;
      have_delta = false;
    }
    if (kind == SLOT && v[0] != slot) return;
    if (phase == SET) {
      phase = VERIFY;  // A Set Status alone never counts as a verified result.
    } else if (phase == READ) {
      before = actual = v;
      phase = READY;
    } else if (phase == VERIFY) {
      actual = v;
      bool same = v == desired;
      if (kind == CLOCK) {
        const auto target = desired[0] + (now - set_at) / 1000;
        same = v[2] == desired[2] && v[1] == desired[1] && v[0] >= target-1 && v[0] <= target+1;
      }
      phase = same ? CONFIRMED : MISMATCH;
    }
    sent = 0;
    since = now;
  }
};
}  // namespace esphome::steinel_mesh::protocol
