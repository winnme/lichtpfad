#include "lpcfg_store.h"
#include "lpcfg_changes.h"
#include <cassert>
#include <iostream>
using esphome::steinel_mesh::LpcfgStore;

// The test oracle is the exact ciphertext emitted by the Manager.
struct Expected {
  const std::string &bytes;
  size_t pos{};
  bool update(const uint8_t *data, size_t n) {
    if (pos + n > bytes.size() || std::memcmp(data, bytes.data() + pos, n)) return false;
    pos += n;
    return true;
  }
  bool finish() const { return pos == bytes.size(); }
};

void stage(LpcfgStore &store, const std::string &data) {
  assert(store.begin(data.size()));
  for (size_t pos = 0; pos < data.size(); pos += 113)
    assert(store.append(pos, reinterpret_cast<const uint8_t *>(data.data() + pos),
                        std::min<size_t>(113, data.size() - pos)));
}

std::string read_active() {
  LpcfgStore reboot;
  assert(reboot.open());
  std::string out;
  assert(reboot.export_to([&](const uint8_t *p, size_t n, size_t offset) {
    assert(offset == out.size());
    out.append(reinterpret_cast<const char *>(p), n);
    return true;
  }));
  return out;
}

int main() {
  std::string input(std::istreambuf_iterator<char>(std::cin), {});
  assert(input.size() > 76);
  std::string previous = input + "old";
  LpcfgStore store;
  assert(store.open() && !store.size());
  LpcfgStore::Binding binding;
  std::array<uint8_t,16> mesh{}, app{};
  mesh.fill(11);
  app.fill(22);
  const uint8_t device[]{2, 1, 2, 3, 4, 5};
  assert(!store.binding(device, false, {}, {}, binding));
  assert(store.binding(device, true, mesh, app, binding) && !binding.paired && binding.key == app);
  auto &record = flash["pair_v1"];
  record = {'L','P','P','1'};
  record.insert(record.end(), device, device + 6);
  record.insert(record.end(), mesh.begin(), mesh.end());
  assert(!store.binding(device, true, mesh, app, binding));
  record.resize(42);
  assert(!store.binding(device, true, mesh, app, binding));
  record[26] = 77;
  assert(store.binding(device, false, {}, {}, binding) && binding.paired &&
         binding.key[0] == 77 && binding.network == mesh);
  assert(store.binding(device, true, mesh, app, binding) && binding.key != app);
  assert(!store.binding(device, true, app, mesh, binding));
  for (int i : {0, 4, 9}) {
    record[i] ^= 1;
    assert(!store.binding(device, true, mesh, app, binding));
    record[i] ^= 1;
  }
  available = 128;
  assert(!store.begin(input.size()));
  available = 4096;
  stage(store, previous);
  Expected old{previous};
  assert(!store.commit() && store.validate(old) && store.commit());
  assert(read_active() == previous);
  assert(store.begin(input.size()));
  auto bytes = reinterpret_cast<const uint8_t *>(input.data());
  // Boot a new reader after each persisted block, including a short final block.
  for (size_t pos = 0; pos < input.size(); pos += LpcfgStore::BLOCK) {
    const size_t count = std::min(LpcfgStore::BLOCK, input.size() - pos);
    assert(store.append(pos, bytes + pos, count));
    assert(read_active() == previous);
  }
  store.discard();
  // Lose the acknowledgement of each block in turn. No partial candidate
  // may become visible and an explicit new upload must still be possible.
  for (size_t pos = 0; pos < input.size(); pos += LpcfgStore::BLOCK) {
    assert(store.begin(input.size()));
    if (pos) assert(store.append(0, bytes, pos));
    fail_commit = true;
    assert(!store.append(pos, bytes + pos, std::min(LpcfgStore::BLOCK, input.size() - pos)));
    fail_commit = false;
    assert(!store.commit() && read_active() == previous);
    store.discard();
  }
  assert(store.begin(input.size()));
  assert(store.append(0, bytes, input.size() - 1));
  assert(read_active() == previous);
  assert(!store.append(0, bytes, 1) && !store.commit());
  store.discard();
  stage(store, input);
  flash.at("a0000")[50] ^= 1;
  Expected corrupt{input};
  assert(!store.validate(corrupt) && !store.commit() && read_active() == previous);
  store.discard();
  stage(store, input);
  Expected good{input};
  assert(store.validate(good) && read_active() == previous);
  fail_commit = true;
  assert(!store.commit() && !store.begin(input.size()));
  fail_commit = false;
  // Simulate power loss after the selector reached flash but before acknowledgment.
  assert(read_active() == input);
  using esphome::steinel_mesh::ConfigChanges;
  ConfigChanges changes;
  assert(changes.load(1, {1}) && changes.sequence == 0);
  assert(!changes.append(1, {{2}, 100, 200, 2, 1}));
  assert(!changes.append(1, {{2}, 100, 100, 2, 3}));
  for (uint32_t i = 0; i < 20; ++i)
    assert(changes.append(1, {{2}, i, i+1, 2, 3}));
  ConfigChanges reopened;
  assert(reopened.load(1, {1}) && reopened.sequence == 20);
  assert(reopened.events[3].actual == 20 && reopened.events[4].before == 4);
  assert(reopened.load(1, {2}) && !reopened.sequence);
  fail_commit = true;
  assert(!reopened.append(1, {{2}, 100, 200, 2, 4}));
  fail_commit = false;
  flash["changes"].resize(10);
  assert(!reopened.load(1, {2}));
  std::cout << read_active();
}
