#pragma once

#include <array>
#include <memory>
#include <new>
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace esphome::steinel_mesh::protocol {
// Only completed, ordinary reads. Writes are unacknowledged, so counting
// their local SDK result as a lamp response would overstate reliability.
struct ReadHealth {
  struct Counts { uint16_t ok{}, missed{}; };
  std::array<Counts, 8> counts{};
  std::array<uint16_t, 16> latency{};
  std::array<int8_t, 8> signal{};
  uint32_t started{};
  uint8_t cursor{}, samples{}, signal_cursor{}, signal_count{};

  struct Window {
    uint16_t bits{};
    uint8_t used{};
    void add(bool success) {
      bits = uint16_t((bits << 1) | success);
      if (used < 16) ++used;
    }
    unsigned successes() const { return __builtin_popcount(static_cast<unsigned>(bits)); }
  };
  Window onoff{}, level{};

  bool weak_link() const {
    // At least eight actual OnOff reads and four recent radio observations.
    if (onoff.used < 8 || 2 * onoff.successes() > onoff.used || signal_count < 4) return false;
    int total = 0;
    for (size_t i = 0; i < signal_count; ++i) total += signal[i];
    return total <= -85 * signal_count;
  }

  bool prefer_level() const {
    // Switch only for a 12.5 percentage point advantage. Keep probing both routes.
    return weak_link() && level.used >= 8 &&
        8 * level.successes() * onoff.used >= (8 * onoff.successes() + onoff.used) * level.used;
  }

  void observe_signal(int rssi) {
    if (rssi >= 0 || rssi < -127) return;
    signal[signal_cursor] = rssi;
    signal_cursor = (signal_cursor + 1) % signal.size();
    if (signal_count < signal.size()) ++signal_count;
  }
  void complete(unsigned kind, bool success, uint32_t now) {
    auto &c = counts[kind <= 6 ? kind : 7];
    if (c.ok == UINT16_MAX || c.missed == UINT16_MAX) {
      c.ok /= 2;
      c.missed /= 2;
    }
    if (!success) { ++c.missed; return; }
    ++c.ok;
    latency[cursor] = std::min<uint32_t>(now - started, UINT16_MAX);
    cursor = (cursor + 1) % latency.size();
    if (samples < latency.size()) ++samples;
  }
};

inline uint32_t crc32(const void* data, size_t size, uint32_t crc = 0) {
  auto bytes = static_cast<const uint8_t*>(data);
  crc = ~crc;
  while (size--) {
    crc ^= *bytes++;
    for (int k = 0; k < 8; ++k) crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
  }
  return ~crc;
}
inline bool decimal_u32(const char *value, size_t length, uint32_t minimum, uint32_t maximum,
                        uint32_t &output) {
  if (length == 0 || minimum > maximum) return false;
  uint32_t parsed = 0;
  for (size_t i = 0; i < length; ++i) {
    if (value[i] < '0' || value[i] > '9') return false;
    const uint32_t digit = value[i] - '0';
    if (digit > maximum || parsed > (maximum - digit) / 10) return false;
    parsed = parsed * 10 + digit;
  }
  if (parsed < minimum) return false;
  output = parsed;
  return true;
}

constexpr size_t MAX_NODES = 16;
constexpr size_t MAX_ELEMENTS = 8;
constexpr size_t MAX_GROUPS = 16;
constexpr uint16_t ONOFF = 1;
constexpr uint16_t LIGHTNESS = 2;
constexpr uint16_t LC = 4;
constexpr uint16_t COLOR_CTL = 0x4000, COLOR_HSL = 0x8000;
constexpr uint16_t VENDOR_LC = 4096, VENDOR_SENSOR = 8192;
constexpr uint16_t LC_SETUP = 1024;
constexpr uint16_t LC_SETUP_UNBOUND = 2048;  // Import evidence only, never a live model.
constexpr uint16_t SENSOR = 8;
constexpr uint16_t SCENE = 16;
constexpr uint16_t SCENE_SETUP = 64;
constexpr uint16_t TIME_SERVER = 128, TIME_SETUP = 256, SCHEDULER_SETUP = 512;
constexpr uint16_t SCHEDULER = 32;
constexpr uint16_t UNKNOWN_BINDING = 0xFFFF;
constexpr uint32_t UNKNOWN_24 = 0xFFFFFF;
constexpr size_t MAX_FIRMWARE_VERSION_LENGTH = 23;

struct FirmwareVersion {
  std::array<uint16_t, 3> core{};
  uint16_t candidate{0};
};
inline bool firmware_version(const char *text, size_t length, FirmwareVersion &output) {
  if (text == nullptr || length == 0 || length > MAX_FIRMWARE_VERSION_LENGTH) return false;
  FirmwareVersion parsed{};
  size_t offset = 0;
  const auto number = [&](uint16_t &value) {
    const size_t start = offset;
    while (offset < length && text[offset] >= '0' && text[offset] <= '9') ++offset;
    uint32_t result;
    if (offset == start || (offset - start > 1 && text[start] == '0') ||
        !decimal_u32(text + start, offset - start, 0, UINT16_MAX, result)) return false;
    value = uint16_t(result); return true;
  };
  for (size_t i = 0; i < parsed.core.size(); ++i) {
    if (i && (offset == length || text[offset++] != '.')) return false;
    if (!number(parsed.core[i])) return false;
  }
  if (offset != length) {
    if (length - offset < 5 || std::memcmp(text + offset, "-rc.", 4) != 0) return false;
    offset += 4;
    if (!number(parsed.candidate) || parsed.candidate == 0) return false;
  }
  if (offset != length) return false;
  output = parsed; return true;
}
inline bool newer_stable_firmware(const char *target, size_t target_length,
                                   const char *current, size_t current_length) {
  FirmwareVersion next{}, installed{};
  return firmware_version(target, target_length, next) && next.candidate == 0 &&
      firmware_version(current, current_length, installed) &&
      (next.core > installed.core || (next.core == installed.core && installed.candidate != 0));
}
// Model presence and individual function support are tracked separately.
constexpr uint16_t F_OUTPUT = 1, F_BRIGHTNESS = 2, F_AUTO = 4, F_THRESHOLD = 8,
                   F_RUN_TIME = 16, F_LUX = 32, F_MOTION = 64, F_MODE = 128;

inline const char *product_name(uint16_t company, uint16_t product) {
  if (company != 0x0563) return "";
  switch (product) {
    case 0x1B1B: return "L 830 SC";
    case 0x1DCE: return "NightmatIQ Plus";
    case 0x1DE0: return "IS 180";
    case 0x1E74: return "L 820 SC";
    case 0x1E79: return "L 810 SC";
    case 0x1E7E: return "L 840 SC";
    case 0x1EBA: return "L 840 C";
    case 0x1EBD: return "L 810 C";
    case 0x1F27: return "L 42 SC";
    default: return "";
  }
}
inline bool firmware_from_vid(uint16_t company, uint16_t product, uint16_t vid,
                              uint8_t &major, uint8_t &minor, uint8_t &patch) {
  // Vendor encoding, not a Bluetooth SIG interpretation of an arbitrary VID.
  if (company != 0x0563 || vid == 0 || vid == 0xFFFF ||
      product == 0 || product == 0xFFFF || product == 0x1DCE) return false;
  major = vid >> 11; minor = (vid >> 6) & 31; patch = vid & 63;
  return true;
}
inline bool revision_string(const uint8_t *data, size_t size, char (&out)[17]) {
  // Revision properties are UTF-8 strings; accept only bounded printable ASCII.
  if (data == nullptr || size == 0 || size > 16) return false;
  size_t end = size;
  while (end && (data[end - 1] == 0 || data[end - 1] == ' ')) --end;
  if (!end) return false;
  for (size_t i = 0; i < end; ++i) if (data[i] < 32 || data[i] > 126) return false;
  std::memcpy(out, data, end); out[end] = 0; return true;
}
template<typename Consumer> bool sensor_descriptors(const uint8_t *data, size_t size, Consumer consume) {
  if (data == nullptr || size < 2 || (size != 2 && size % 8 != 0)) return false;
  // A two-byte reply means the requested descriptor does not exist.
  if (size == 2) return true;
  for (size_t i = 0; i < size; i += 8) consume(uint16_t(data[i]) | (uint16_t(data[i + 1]) << 8));
  return true;
}

inline uint16_t le16(const uint8_t *p) { return uint16_t(p[0]) | (uint16_t(p[1]) << 8); }
inline uint32_t le24(const uint8_t *p) { return uint32_t(le16(p)) | (uint32_t(p[2]) << 16); }
inline bool unicast(uint32_t address) { return address > 0 && address < 0x8000; }
inline bool group(uint16_t address) { return address >= 0xC000 && address <= 0xFEFF; }
inline bool deadline_pending(uint32_t now, uint32_t deadline) {
  return deadline != 0 && int32_t(now - deadline) < 0;
}
struct ConfirmedMode {
  uint32_t confirmed_at{0}, verify_after{0};
  int8_t value{-1};
  bool writing{false}, verifying{false};

  void begin_write() { writing = true; verifying = false; }
  void finish_write(uint32_t now) { writing = false; verifying = true; verify_after = now; }
  void observe(uint32_t now, int8_t on, int8_t automatic,
               uint32_t on_seen, uint32_t automatic_seen, uint32_t stale_after) {
    if (value >= 0 && (now - confirmed_at >= stale_after || automatic < 0 ||
                      (value != 0 && on < 0))) {
      value = -1; confirmed_at = 0;
    }
    if (writing || automatic < 0 || automatic_seen == 0) return;
    const uint32_t boundary = verifying ? verify_after : confirmed_at;
    const auto fresh = [&](uint32_t seen) {
      return seen != 0 && (boundary == 0 ||
          (verifying ? int32_t(seen - boundary) >= 0 : int32_t(seen - boundary) > 0));
    };
    if (!fresh(automatic_seen) || (automatic == 0 && (on < 0 || !fresh(on_seen)))) return;
    // Manual mode depends on two separate replies. Never mix a new output
    // with the LC reading from before the command or previous polling cycle.
    value = automatic == 1 ? 0 : on == 1 ? 1 : 2;
    confirmed_at = automatic == 1 || int32_t(automatic_seen - on_seen) >= 0 ? automatic_seen : on_seen;
    verifying = false;
  }
};
static_assert(sizeof(ConfirmedMode) <= 12);
struct PendingControls {
  std::array<uint32_t, 6> values{}, after{};
  uint8_t pending{0}, writing{0}, changed{0};
  // LC properties occupy three bytes on the wire, including the unknown sentinel.
  struct Property {
    uint8_t bytes[3]{0xff, 0xff, 0xff};
    operator uint32_t() const { return le24(bytes); }
    Property &operator=(uint32_t value) {
      bytes[0] = uint8_t(value);
      bytes[1] = uint8_t(value >> 8);
      bytes[2] = uint8_t(value >> 16);
      return *this;
    }
  };
  std::array<Property, 2> previous{}, readback{};

  bool has(size_t index) const { return index < values.size() && (pending & (1U << index)); }
  void cancel(size_t index) { pending &= ~(1U << index); writing &= ~(1U << index); }
  void begin(size_t index, uint32_t value, uint32_t now) {
    values[index] = value; after[index] = now;
    pending |= 1U << index; writing |= 1U << index;
  }
  void ready(size_t index, uint32_t now) {
    if (!has(index)) return;
    after[index] = now; writing &= ~(1U << index);
  }
  bool observe(size_t index, int64_t value, uint32_t seen, uint32_t now) {
    if (!has(index)) {
      if ((index == 3 || index == 4) && !(changed & (1U << index)))
        previous[index - 3] = seen && now - seen < 180000 && value >= 0 ? uint32_t(value) : UNKNOWN_24;
      return false;
    }
    const bool confirmed = !(writing & (1U << index)) && value >= 0 && uint32_t(value) == values[index] &&
        seen != 0 && int32_t(seen - after[index]) >= 0;
    if (!confirmed && now - after[index] < 60000) return false;
    if (confirmed && (index == 3 || index == 4) && value < UNKNOWN_24 &&
        int32_t(seen - after[index]) > 0 && now - after[index] < 60000 &&
        previous[index - 3] != uint32_t(value)) {
      readback[index - 3] = uint32_t(value);
      changed |= 1U << index;
    }
    cancel(index); return true;
  }
};
static_assert(sizeof(PendingControls) <= 64);
inline bool matching_reply(uint16_t expected_address, uint32_t expected_request,
                           uint32_t expected_status, uint16_t expected_property,
                           uint16_t address, uint32_t request, uint32_t status,
                           uint16_t property, bool success) {
  return expected_address == address && expected_request == request &&
         ((!success && status == 0) || (expected_status == status && expected_property == property));
}
inline uint16_t capability(uint16_t model) {
  switch (model) {
    case 0x1000: return ONOFF;
    case 0x1300: return LIGHTNESS;
    case 0x130F: return LC;
    case 0x1310: return LC_SETUP;
    case 0x1100: return SENSOR;
    case 0x1203: return SCENE;  // 0x1200 is Time Server, not Scene Server.
    case 0x1206: return SCHEDULER;
    default: return 0;
  }
}

inline uint16_t binding_capability(uint16_t model) {
  switch (model) {
    case 0x1200: return TIME_SERVER;
    case 0x1201: return TIME_SETUP;
    case 0x1204: return SCENE_SETUP;
    case 0x1207: return SCHEDULER_SETUP;
    case 0x1303: return COLOR_CTL;
    case 0x1307: return COLOR_HSL;
    default: return capability(model);
  }
}
inline bool matching_models(uint16_t imported, uint16_t live) {
  // Setup and vendor capabilities are additional evidence. They must never
  // invalidate the mandatory SIG controls of a legacy composition report.
  return (imported & (ONOFF | LIGHTNESS | LC | SENSOR | SCENE | SCHEDULER) & ~live) == 0;
}
struct LocalAllocation {
  std::array<uint8_t,16> network{}, pending{};
  uint16_t next{0x100}, address{};
  bool reserve(const std::array<uint8_t,16> &uuid) {
    // One whole block per attempt covers even the maximum 255 elements
    // advertised by an incompatible peer before its composition is known.
    if (address || next < 0x100 || next > 0x7F00 || (next & 255) ||
        uuid == std::array<uint8_t,16>{}) return false;
    pending = uuid;
    address = next;
    next += 0x100;
    return true;
  }
};
struct Element {
  uint16_t capabilities{0};
  uint16_t app_key{UNKNOWN_BINDING};
  uint16_t sensor_group{0};
};
struct Node {
  std::array<uint8_t, 16> uuid{};
  std::array<uint8_t, 16> device_key{};
  std::array<Element, MAX_ELEMENTS> elements{};
  char name[48]{};
  uint16_t address{0};
  uint16_t company_id{0};
  uint16_t product_id{0};
  uint8_t element_count{0};
  bool selected{false};
  bool nightmatiq{false};
  uint16_t scene{6};
};
struct CatalogV1 {
  uint32_t magic{0x534D4331};
  uint16_t version{1};
  uint16_t count{0};
  std::array<uint8_t, 16> mesh_uuid{};
  std::array<Node, MAX_NODES> nodes{};
};
struct SceneReservations {
  std::array<uint16_t, 64> numbers{};
  bool add(uint16_t number) {
    if (!number) return true;
    for (auto &entry : numbers) {
      if (entry == number) return true;
      if (!entry) { entry = number; return true; }
    }
    return false;
  }
};
struct Catalog : CatalogV1 {
  SceneReservations reserved{};
  bool protected_scene(uint16_t number) const {
    if (number <= 3 || number == 6) return true;
    for (size_t i = 0; i < count; ++i) if (nodes[i].scene == number) return true;
    return std::find(reserved.numbers.begin(), reserved.numbers.end(), number) != reserved.numbers.end();
  }
};
inline int element_with(const Node &node, uint16_t cap) {
  for (size_t i = 0; i < node.element_count && i < MAX_ELEMENTS; ++i)
    if ((node.elements[i].capabilities & cap) != 0) return int(i);
  return -1;
}
inline int output_element(const Node &node) {
  for (size_t i = 0; i < node.element_count && i < MAX_ELEMENTS; ++i)
    if ((node.elements[i].capabilities & (ONOFF | LIGHTNESS)) == (ONOFF | LIGHTNESS)) return int(i);
  return element_with(node, ONOFF);
}
inline bool lc_properties(const Node &node) {
  const int server = element_with(node, LC);
  if (server < 0) return false;
  // Older exports omit Setup entirely. Never infer a binding across elements.
  return element_with(node, LC_SETUP | LC_SETUP_UNBOUND) < 0 ||
         (node.elements[server].capabilities & LC_SETUP) != 0;
}
inline uint16_t possible_functions(const Node &node) {
  uint16_t functions = 0;
  if (element_with(node, ONOFF) >= 0) functions |= F_OUTPUT;
  if (element_with(node, LIGHTNESS) >= 0) functions |= F_BRIGHTNESS;
  if (element_with(node, LC) >= 0) functions |= F_AUTO;
  if (lc_properties(node)) functions |= F_THRESHOLD | F_RUN_TIME;
  if (element_with(node, SENSOR) >= 0) functions |= F_LUX | F_MOTION;
  if (node.nightmatiq && (functions & (F_OUTPUT | F_AUTO)) == (F_OUTPUT | F_AUTO) &&
      element_with(node, SCENE) >= 0) functions |= F_MODE;
  if (node.nightmatiq) functions &= ~(F_BRIGHTNESS | F_RUN_TIME | F_MOTION);
  return functions;
}
inline uint16_t initial_functions(const Node &node, uint16_t retained) {
  if (node.nightmatiq && node.company_id == 0x0563 && node.product_id == 0x1DCE)
    retained |= F_OUTPUT | F_AUTO | F_THRESHOLD | F_LUX | F_MODE;
  return retained & possible_functions(node);
}
inline bool same_node(const Node &a, const Node &b) {
  const std::array<uint8_t, 16> empty{};
  if (a.uuid != empty && b.uuid != empty) return a.uuid == b.uuid;
  return a.address == b.address && a.device_key == b.device_key;
}
inline uint32_t node_identity(const Node &node, const std::array<uint8_t, 16> &mesh_uuid) {
  uint32_t value = 2166136261U;
  const std::array<uint8_t, 16> empty{};
  const auto &bytes = node.uuid == empty ? node.device_key : node.uuid;
  for (auto byte : bytes) value = (value ^ byte) * 16777619U;
  for (auto byte : mesh_uuid) value = (value ^ byte) * 16777619U;
  return value == 0 ? 1 : value;
}
inline bool valid_catalog(const Catalog &catalog) {
  if (catalog.magic != 0x534D4331 || catalog.version != 1 || catalog.count > MAX_NODES) return false;
  for (size_t i = 0; i < catalog.count; ++i) {
    const auto &n = catalog.nodes[i];
    if (!unicast(n.address) || n.element_count == 0 || n.element_count > MAX_ELEMENTS ||
        !unicast(uint32_t(n.address) + n.element_count - 1) || n.name[47] != '\0') return false;
    for (size_t j = 0; j < i; ++j) {
      const auto &other = catalog.nodes[j];
      if (same_node(n, other) ||
          (n.address < uint32_t(other.address) + other.element_count &&
           other.address < uint32_t(n.address) + n.element_count)) return false;
    }
  }
  return true;
}
inline bool add_group(std::array<uint16_t, MAX_GROUPS> &groups, size_t &count, uint16_t address) {
  if (!group(address)) return address == 0;
  for (size_t i = 0; i < count; ++i) if (groups[i] == address) return true;
  if (count == groups.size()) return false;
  groups[count++] = address;
  return true;
}

struct SensorRecord { uint16_t property; const uint8_t *value; size_t length; };
struct SensorReadings {
  struct Value {
    uint32_t seen{0};
    uint16_t property{0};
    uint8_t element{0}, length{0};
    std::array<uint8_t, 8> raw{};
  };
  std::array<Value, 8> values{};
  uint8_t count{0};
  bool overflow{false};
  bool store(uint8_t element, const SensorRecord &record, uint32_t now) {
    if (element >= MAX_ELEMENTS || record.length > 127 ||
        (record.length != 0 && record.value == nullptr)) return false;
    size_t index = 0;
    for (; index < count; ++index)
      if (values[index].element == element && values[index].property == record.property) break;
    if (index == values.size()) { overflow = true; return false; }
    if (index == count) ++count;
    auto &value = values[index];
    value.element = element; value.property = record.property;
    value.length = record.length; value.seen = now;
    value.raw.fill(0);
    if (record.length) std::memcpy(value.raw.data(), record.value, std::min(record.length, value.raw.size()));
    return true;
  }
};
static_assert(sizeof(SensorReadings) <= 164, "Sensor diagnostics must remain bounded");
inline bool composition_allows(bool checked, bool matches) { return !checked || matches; }

// Copies are independent HTTP snapshots. Callers check allocation before use.
template<class T, size_t N> struct SessionBuffer {
  std::unique_ptr<std::array<T,N>> storage;
  bool allocate() {
    if (!storage) storage.reset(new (std::nothrow) std::array<T,N>{});
    return bool(storage);
  }
  SessionBuffer() = default;
  SessionBuffer(SessionBuffer&&) = default;
  SessionBuffer& operator=(SessionBuffer&&) = default;
  SessionBuffer(const SessionBuffer& other) { *this = other; }
  SessionBuffer& operator=(const SessionBuffer& other) {
    if (!other.storage) storage.reset();
    else if (allocate()) *storage = *other.storage;
    return *this;
  }
  static constexpr size_t BYTES = sizeof(std::array<T,N>);
  T* data() { return storage ? storage->data() : nullptr; }
  constexpr size_t size() const { return N; }
  T& operator[](size_t i) { return (*storage)[i]; }
  const T& operator[](size_t i) const { return (*storage)[i]; }
};

struct DeviceDiagnostics {
  static constexpr uint32_t DURATION_MS = 180000;
  enum Event : uint8_t { SENT, SEND_ERROR, RESPONSE, TIMEOUT, INVALID, PUBLICATION };
  struct Packet {
    uint32_t sequence{}, elapsed_ms{}, opcode{};
    int32_t error{};
    uint16_t property{}, length{};
    uint8_t element{}, event{}, stored{};
    std::array<uint8_t, 128> raw{};
  };
  uint32_t id{}, started{}, next_probe{}, sequence{};
  uint16_t address{}, composition_length{};
  uint8_t node{}, elements{}, probe{}, count{}, head{};
  bool running{}, probe_complete{}, composition_valid{};
  uint32_t stopped_at{};
  SessionBuffer<uint8_t, 512> composition_data{};
  SessionBuffer<Packet, 8> packets{};

  bool allocate() { return packets.allocate() && composition_data.allocate(); }
  bool active(uint32_t now) const { return running && now - started < DURATION_MS; }
  bool contains(uint16_t source, uint32_t now) const {
    return active(now) && source >= address && source - address < elements;
  }
  bool start(uint32_t now, uint32_t session, uint8_t index, uint16_t target, uint8_t element_count) {
    if (!allocate()) return false;
    auto composition = std::move(composition_data);
    auto buffer = std::move(packets);
    *this = DeviceDiagnostics{};
    packets = std::move(buffer);
    composition_data = std::move(composition);
    id = session; started = now; next_probe = now; node = index;
    address = target; elements = element_count; running = true; return true;
  }
  void record(uint32_t now, uint16_t source, Event type, uint32_t opcode,
              uint16_t property = 0, const uint8_t *data = nullptr, size_t length = 0, int32_t error = 0) {
    if (!contains(source, now) || (length && data == nullptr)) return;
    auto &packet = packets[head]; packet = Packet{};
    packet.sequence = ++sequence; packet.elapsed_ms = now - started;
    packet.opcode = opcode; packet.property = property; packet.error = error;
    packet.element = source - address; packet.event = type;
    packet.length = std::min<size_t>(length, 65535);
    packet.stored = std::min(length, packet.raw.size());
    if (packet.stored) std::memcpy(packet.raw.data(), data, packet.stored);
    head = (head + 1) % packets.size();
    if (count < packets.size()) ++count;
  }
  const Packet &packet(size_t index) const {
    return packets[(head + packets.size() - count + index) % packets.size()];
  }
  void composition(uint32_t now, uint16_t source, const uint8_t *data, size_t length, bool valid) {
    if (!contains(source, now) || source != address || data == nullptr) return;
    composition_data.storage->fill(0);
    composition_length = std::min<size_t>(length, 65535);
    composition_valid = valid;
    std::memcpy(composition_data.data(), data, std::min(length, composition_data.size()));
  }
};
static_assert(sizeof(DeviceDiagnostics) + decltype(DeviceDiagnostics::packets)::BYTES + 512 <= 2048, "One bounded diagnostic session per gateway");

struct StateTrace {
  static constexpr uint32_t DURATION_MS = 180000;
  static constexpr uint16_t OBSOLETE_READ = 2;
  enum Event : uint8_t { QUEUED, SEND, RESPONSE, TIMEOUT, SEND_ERROR, SDK_RESULT, COMPLETED, WAIT, RECEIVED };
  enum Blocker : uint16_t {
    NOT_READY = 1, RESTARTING = 2, COMPLETION_PENDING = 4, ACCESS_BUSY = 8,
    COMPOSITION_BUSY = 16, CONTROL_BUSY = 32, CONTROL_PENDING = 64, LEGACY_POLL = 128,
    REQUEST_GAP = 256
  };
  struct Entry {
    uint32_t sequence{}, at{}, opcode{}, request{}, detail{};
    int32_t error{};
    uint16_t node{}, address{}, flags{};
    uint8_t queue_depth{}, attempt{};
    uint8_t event{}, sdk_event{}, kind{}, step{}, tid{}, length{};
    int8_t before_on{-1}, before_auto{-1}, after_on{-1}, after_auto{-1};
    std::array<uint8_t, 3> raw{};
  };
  SessionBuffer<Entry, 32> entries{};
  uint32_t id{}, started_at{}, stopped_at{}, sequence{};
  uint32_t wait_request{};
  uint16_t wait_flags{}, wait_address{};
  uint8_t head{}, count{}, wait_depth{};
  bool running{}, expired{};

  void clear() {
    *this = StateTrace{};
  }
  bool start(uint32_t now, uint32_t session) {
    if (!entries.allocate()) return false;
    auto buffer = std::move(entries);
    clear(); entries = std::move(buffer);
    id = session; started_at = now; running = true; return true;
  }
  void stop(uint32_t now) {
    if (running) stopped_at = now;
    running = false;
  }
  bool active(uint32_t now) {
    if (running && now - started_at >= DURATION_MS) {
      stop(started_at + DURATION_MS); expired = true;
    }
    return running;
  }

  void record(uint32_t now, uint16_t node, uint16_t address, Event event,
              uint32_t opcode, uint32_t request, uint8_t sdk_event, uint8_t kind,
              uint8_t step, uint8_t tid, int8_t before_on, int8_t before_auto,
              int8_t after_on, int8_t after_auto, const uint8_t *data = nullptr,
              size_t length = 0, int32_t error = 0, uint8_t queue_depth = 0,
              uint8_t attempt = 0, uint16_t flags = 0, uint32_t detail = 0) {
    if (!active(now) || (length && data == nullptr)) return;
    auto &entry = entries[head]; entry = Entry{};
    entry.sequence = ++sequence;
    entry.at = now; entry.node = node; entry.address = address;
    entry.event = event; entry.opcode = opcode; entry.request = request;
    entry.sdk_event = sdk_event; entry.kind = kind; entry.step = step; entry.tid = tid;
    entry.before_on = before_on; entry.before_auto = before_auto;
    entry.after_on = after_on; entry.after_auto = after_auto; entry.error = error;
    entry.queue_depth = queue_depth; entry.attempt = attempt; entry.flags = flags; entry.detail = detail;
    entry.length = std::min(length, entry.raw.size());
    if (entry.length) std::memcpy(entry.raw.data(), data, entry.length);
    head = (head + 1) % entries.size();
    if (count < entries.size()) ++count;
  }
  void wait(uint32_t now, uint8_t depth, uint16_t flags, uint16_t address,
            uint32_t request, uint32_t delay) {
    if (!active(now)) return;
    if (depth == 0) flags = 0;
    if (flags == wait_flags && address == wait_address && request == wait_request && depth == wait_depth) return;
    const bool relevant = flags != 0 || wait_flags != 0;
    wait_flags = flags; wait_address = address; wait_request = request; wait_depth = depth;
    if (relevant) record(now, 0, address, WAIT, 0, request, 0, 0, 0, 0,
                         -1, -1, -1, -1, nullptr, 0, 0, depth, 0, flags, delay);
  }
  const Entry &entry(size_t index) const {
    return entries[(head + entries.size() - count + index) % entries.size()];
  }
};
static_assert(sizeof(StateTrace) + decltype(StateTrace::entries)::BYTES <= 2048, "Command trace uses at most 2 KiB per gateway");

inline uint32_t stale_interval(size_t fields) {
  return std::max<uint32_t>(180000, uint32_t(fields) * 3700 + 60000);
}
// Validate the entire packet before permitting a caller to publish any of it.
template<typename Consumer> bool sensor_records(const uint8_t *data, size_t size, Consumer consume) {
  if (size != 0 && data == nullptr) return false;
  const auto walk = [&](bool publish) {
    size_t offset = 0;
    while (offset < size) {
      const bool b = (data[offset] & 1) != 0;
      const size_t header = b ? 3 : 2;
      if (size - offset < header) return false;
      const uint8_t encoded = b ? data[offset] >> 1 : (data[offset] >> 1) & 15;
      const size_t length = b && encoded == 127 ? 0 : size_t(encoded) + 1;
      if (size - offset - header < length) return false;
      const uint16_t property = b ? le16(data + offset + 1) : le16(data + offset) >> 5;
      if (publish) consume(SensorRecord{property, data + offset + header, length});
      offset += header + length;
    }
    return true;
  };
  return walk(false) && walk(true);
}

// Only constructed after validating the complete page. Snapshots can outlive
// the node lock while streaming HTTP responses.
struct ModelPage {
  // Signed element offset + 1. Zero is unknown. Publish immutable pages to
  // the HTTP task since it can still be serializing the previous snapshot.
  int8_t evidence[3]{};
  uint16_t key{UNKNOWN_BINDING};
  static int slot(uint16_t cid, uint16_t mid) {
    if (cid == 0xffff && mid == 0x1310) return 0;
    if (cid == 0x0563 && mid == 0x1001) return 1;
    if (cid == 0x0563 && mid == 0x1003) return 2;
    return -1;
  }
  int binding(uint8_t element, uint16_t cid, uint16_t mid, uint16_t app) const {
    const int index = slot(cid, mid);
    if (index < 0 || app != key) return -1;
    const int code = evidence[index];
    return code == element + 1 ? 1 : code == -(element + 1) ? 0 : -1;
  }
  static bool record(std::shared_ptr<ModelPage> &page, uint8_t element, uint16_t cid,
                     uint16_t mid, uint16_t app, bool bound) {
    const int index = slot(cid, mid);
    if (!page || index < 0 || app > 4095 || element >= MAX_ELEMENTS) return false;
    bool found = false;
    page->visit([&](uint8_t e, uint16_t c, uint16_t m) {
      if (e == element && c == cid && m == mid) found = true;
    });
    if (!found) return false;
    if (page.use_count() > 1) {
      std::shared_ptr<ModelPage> next(new (std::nothrow) ModelPage(*page));
      if (!next) {
        page.reset();
        return false;
      }
      page = next;
    }
    if (page->key != app) std::memset(page->evidence, 0, sizeof(page->evidence));
    page->key = app;
    page->evidence[index] = bound ? element + 1 : -(element + 1);
    return true;
  }
  static std::shared_ptr<ModelPage> copy(const uint8_t *data, size_t size,
                                         const std::shared_ptr<ModelPage> &previous = {}) {
    if (!data || size > sizeof(bytes)) return {};
    if (previous && size == previous->length && !std::memcmp(data, previous->bytes, size)) return previous;
    std::shared_ptr<ModelPage> result(new (std::nothrow) ModelPage);
    if (result) {
      result->length = size;
      std::memcpy(result->bytes, data, size);
    }
    return result;
  }
  uint16_t length{};
  uint8_t bytes[512]{};
  template<class Visitor> void visit(Visitor visitor) const {
    size_t off = 10;
    for (uint8_t element = 0; off + 4 <= length; ++element) {
      const auto sig = bytes[off + 2], vendor = bytes[off + 3];
      off += 4;
      if (off + 2 * sig + 4 * vendor > length) return;
      for (int i = 0; i < sig; ++i, off += 2) visitor(element, 0xFFFF, le16(bytes + off));
      for (int i = 0; i < vendor; ++i, off += 4) visitor(element, le16(bytes + off), le16(bytes + off + 2));
    }
  }
};
inline bool composition(const uint8_t *data, size_t size, std::array<uint16_t, MAX_ELEMENTS> &caps,
                        uint8_t &count, bool include_setup = false, bool include_vendor = false) {
  if (data == nullptr || size < 10) return false;
  std::array<uint16_t, MAX_ELEMENTS> parsed{};
  size_t offset = 10;
  uint8_t elements = 0;
  while (offset < size) {
    if (size - offset < 4 || elements == MAX_ELEMENTS) return false;
    const uint8_t sig = data[offset + 2], vendor = data[offset + 3];
    offset += 4;
    const size_t needed = size_t(sig) * 2 + size_t(vendor) * 4;
    if (needed > size - offset) return false;
    for (size_t i = 0; i < sig; ++i) {
      const auto model = le16(data + offset + i * 2);
      // Setup is live evidence only. Keep the imported catalog and report masks stable.
      parsed[elements] |= !include_setup ? capability(model) :
          model == 0x1204 ? SCENE_SETUP : model == 0x1200 ? TIME_SERVER :
          model == 0x1201 ? TIME_SETUP : model == 0x1207 ? SCHEDULER_SETUP : capability(model);
    }
    if (include_vendor) {
      for (size_t i = 0; i < vendor; ++i) {
        const auto *v = data + offset + sig * 2 + i * 4;
        if (le16(v) == 0x0563) {
          if (le16(v + 2) == 0x1001) parsed[elements] |= VENDOR_LC;
          if (le16(v + 2) == 0x1003) parsed[elements] |= VENDOR_SENSOR;
        }
      }
    }
    offset += needed;
    ++elements;
  }
  if (elements == 0) return false;
  caps = parsed;
  count = elements;
  return true;
}
}  // namespace esphome::steinel_mesh::protocol
