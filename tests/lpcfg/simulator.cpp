// Runs only in the isolated demo. Use the firmware store and a simulated NVS.
#include "lpcfg_runtime.h"
#include "lpcfg_changes.h"
#include "mesh_protocol.h"
#include "lpcfg_store.h"
#include <iostream>
#include <stdexcept>
#include <vector>

using namespace esphome::steinel_mesh;
using Bytes = std::vector<uint8_t>;

void check(bool ok) {
  if (!ok) throw std::runtime_error("invalid simulation");
}

Bytes frame(size_t limit) {
  uint8_t size[4];
  check(bool(std::cin.read(reinterpret_cast<char *>(size), 4)));
  size_t n = runtime::word(size) | (size_t(runtime::word(size + 2)) << 16);
  check(n && n <= limit);
  Bytes b(n);
  check(bool(std::cin.read(reinterpret_cast<char *>(b.data()), n)));
  return b;
}

struct Image {
  Bytes archive = frame(LpcfgStore::MAX_BYTES);
  Bytes plan = frame(runtime::HEADER + runtime::ROW * runtime::LIMIT);
};

struct Verifier {
  const Bytes &expected;
  size_t pos{};
  bool update(const uint8_t *p, size_t n) {
    if (pos + n > expected.size() || std::memcmp(p, expected.data() + pos, n)) return false;
    pos += n;
    return true;
  }
  bool finish() const { return pos == expected.size(); }
};

const char *key(bool slot) { return slot ? "runtime_b" : "runtime_a"; }

runtime::Plan boot(const Image &expected) {
  LpcfgStore store;
  uint32_t active{};
  check(store.open() && nvs_get_u32(1, "active", &active) == ESP_OK);
  Verifier v{expected.archive};
  check(store.export_to([&](const uint8_t *p, size_t n, size_t) { return v.update(p, n); }) && v.finish());
  const auto &bytes = flash.at(key(active & 1));
  runtime::Plan plan;
  uint8_t header[32];
  check(store.header(header) && bytes == expected.plan &&
        runtime::decode(bytes.data(), bytes.size(), header, nullptr, plan));
  return plan;
}

enum class Stop { NONE, PARTIAL, CORRUPT, VALIDATED, SELECTED };

void install(const Image &image, const runtime::Plan *active, Stop stop) {
  LpcfgStore store;
  const auto &b = image.archive;
  check(store.open() && store.begin(b.size()));
  uint32_t selector{};
  if (active) check(nvs_get_u32(1, "active", &selector) == ESP_OK);
  const size_t limit = stop == Stop::PARTIAL ? b.size() - 1 : b.size();
  for (size_t offset = 0; offset < limit; offset += 113)
    check(store.append(offset, b.data() + offset, std::min<size_t>(113, limit - offset)));
  if (stop == Stop::PARTIAL) {
    check(!store.commit());
    return;
  }
  if (stop == Stop::CORRUPT) flash.at((selector & 1) ? "a0000" : "b0000").at(50) ^= 1;
  Verifier v{b};
  if (stop == Stop::CORRUPT) {
    check(!store.validate(v) && !store.commit());
    return;
  }
  check(store.validate(v));
  const auto *slot = key(!(selector & 1));
  check(nvs_set_blob(1, slot, image.plan.data(), image.plan.size()) == ESP_OK && nvs_commit(1) == ESP_OK);
  const auto &runtime_bytes = flash.at(slot);
  runtime::Plan pending;
  check(runtime_bytes == image.plan &&
        runtime::decode(runtime_bytes.data(), runtime_bytes.size(), b.data(), active, pending));
  if (stop == Stop::VALIDATED) return;
  // Simulate a lost acknowledgement after the selector reached flash.
  fail_commit = stop == Stop::SELECTED;
  check(store.commit() == !fail_commit);
  fail_commit = false;
}

// A virtual lamp replies in the native wire units. A stale response and a
// timeout must never produce a journal entry. Check the subsequent readback
// by reopening the journal, rather than considering submission a success.
unsigned verify_lamp(const runtime::Plan &from, const runtime::Product &p) {
  const auto *old = from.find(p.address);
  check(old != nullptr);
  unsigned mask = 0;
  for (uint8_t field : {3, 4}) {
    const uint32_t before = field == 3 ? old->lux * 100u : old->seconds * 1000u;
    const uint32_t wanted = field == 3 ? p.lux * 100u : p.seconds * 1000u;
    if (before == wanted) continue;
    protocol::PendingControls controls;
    check(!controls.observe(field, before, 100, 100));
    controls.begin(field, wanted, 200);
    controls.ready(field, 210);
    check(!controls.observe(field, wanted, 209, 211));
    check(controls.observe(field, before, 215, 60211) && controls.changed == 0);
    controls.begin(field, wanted, 60300);
    controls.ready(field, 60310);
    check(controls.observe(field, wanted, 60400, 60400) && controls.changed == (1u << field));
    ConfigChanges journal;
    check(journal.load(1, from.network));
    check(journal.append(1, {p.id, controls.previous[field - 3], controls.readback[field - 3], p.address, field}));
    ConfigChanges reboot;
    check(reboot.load(1, from.network) && reboot.sequence == journal.sequence && reboot.sequence);
    const auto &event = reboot.events[(reboot.sequence - 1) % reboot.LIMIT];
    check(event.uuid == p.id && event.address == p.address && event.field == field &&
          event.before == before && event.actual == wanted);
    mask |= 1u << (field - 3);
  }
  return mask;
}

int main() try {
  Image base, draft, restore;
  check(std::cin.peek() == EOF);
  install(base, nullptr, Stop::NONE);
  auto current = boot(base);
  for (auto fault : {Stop::PARTIAL, Stop::CORRUPT, Stop::VALIDATED}) {
    install(draft, &current, fault);
    current = boot(base);
  }
  const auto initial = current;
  install(draft, &current, Stop::SELECTED);
  current = boot(draft);
  std::array<unsigned, runtime::LIMIT> confirmed{};
  for (unsigned i = 0; i < current.count; ++i) confirmed[i] = verify_lamp(initial, current.products[i]);
  install(restore, &current, Stop::NONE);
  const auto restored = boot(restore);
  check(restored.count == current.count && base.plan.size() == restore.plan.size() &&
        std::equal(base.plan.begin() + 28, base.plan.end(), restore.plan.begin() + 28));
  for (unsigned i = 0; i < restored.count; ++i) verify_lamp(current, restored.products[i]);
  // Return only the decoded, effective settings from the rebooted candidate.
  for (unsigned i = 0; i < current.count; ++i) {
    const auto &p = current.products[i];
    std::cout << p.address << ' ' << p.group << ' ' << p.scene << ' ' << p.source << ' '
              << p.leader << ' ' << p.motion << ' ' << unsigned(p.mode) << ' '
              << unsigned(p.main) << ' ' << unsigned(p.base) << ' ' << unsigned(p.constant)
              << ' ' << p.seconds << ' ' << p.base_seconds << ' ' << p.lux << ' ' << confirmed[i] << '\n';
  }
} catch (...) {
  return 1;
}
