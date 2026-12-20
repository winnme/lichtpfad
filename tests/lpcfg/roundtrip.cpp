#include "lpcfg_store.h"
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
  available = 128;
  assert(!store.begin(input.size()));
  available = 4096;
  stage(store, previous);
  Expected old{previous};
  assert(!store.commit() && store.validate(old) && store.commit());
  assert(read_active() == previous);
  assert(store.begin(input.size()));
  auto bytes = reinterpret_cast<const uint8_t *>(input.data());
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
  std::cout << read_active();
}
