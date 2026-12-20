#pragma once
#include <vector>
#include <type_traits>

#include "mesh_protocol.h"

namespace esphome::steinel_mesh::groups {
enum Step : uint8_t {
  IDENTITY,
  MOTION,
  PUB,
  LC_SUB,
  ON_SUB,
  DIM_SUB,
  SCENE_SUB,
  SETUP,
  TIME_BIND,
  TIME_SETUP_BIND,
  SCHEDULER_BIND,
  SCHEDULER_SETUP_BIND,
  LC_SETUP_BIND,
  VENDOR_LC_BIND,
  VENDOR_SENSOR_BIND,
  REGISTER,
  SCENE,
  LC,
  OM,
  LEVEL,
  OUTPUT,
  CHANGE,
  EXECUTE,
  MODE,
  ACTUATE,
  END
};
struct List {
  std::array<uint16_t, 16> values{};
  int count{-1};
  bool parse(const uint8_t* data, size_t size, bool scenes = false) {
    count = -1;
    if (size % 2 || size > 2 * values.size() || (size && !data)) return false;
    for (size_t i = 0; i < size / 2; i++) {
      auto v = protocol::le16(data + 2 * i);
      if (scenes ? !v : v < 0x8000) return false;
      values[i] = v;
    }
    count = size / 2;
    return true;
  }
  bool has(uint16_t v) const {
    for (int i = 0; i < count; i++)
      if (values[i] == v) return true;
    return false;
  }
};
struct Publication {
  uint16_t address{}, index{};
  bool credential{};
  uint8_t ttl{}, period{}, transmit{};
  bool same(const Publication& p) const {
    return address == p.address &&
           (!address || (index == p.index && credential == p.credential && ttl == p.ttl &&
                         period == p.period && transmit == p.transmit));
  }
  Publication to(uint16_t group, uint16_t app) const {
    Publication p = *this;
    if (!address) p = {0, app, false, 255, 0, 0};
    p.address = group;
    return p;
  }
};
struct Member {
  uint8_t node{}, sensor{255}, timeouts{}, errors{};
  bool full{}, identity{}, pub_known{}, sensor_seen{};
  std::array<uint16_t, protocol::MAX_ELEMENTS> caps{};
  Publication pub{};
  List lc_sub, on_sub, dim_sub, scene_sub, scenes;
  int8_t bindings[7]{-1, -1, -1, -1, -1, -1, -1};
  int setup{-1}, level{-1}, result{-1};
  List& subscriptions(Step s) {
    return s == LC_SUB ? lc_sub : s == DIM_SUB ? dim_sub : s == SCENE_SUB ? scene_sub : on_sub;
  }
  int current{-1}, target{-1}, mode{-1}, om{-1}, on{-1}, rssi{-128};
  uint32_t rtt{};
  bool motion(uint8_t element, const uint8_t* data, size_t size) {
    bool found = false;
    if (!protocol::sensor_records(data, size, [&](auto r) {
          if (r.length == 1 &&
              ((r.property == 0x42 && *r.value <= 200) || (r.property == 0x4d && *r.value <= 1)))
            found = true;
        }))
      return false;
    sensor_seen = true;
    if (found) sensor = element;
    return true;
  }
  bool known(Step step) const {
    if (step >= TIME_BIND && step <= VENDOR_SENSOR_BIND) return bindings[step - TIME_BIND] >= 0;
    switch (step) {
      case IDENTITY:
        return identity;
      case MOTION:
        return sensor != 255;
      case PUB:
        return pub_known;
      case LC_SUB:
        return lc_sub.count >= 0;
      case ON_SUB:
        return on_sub.count >= 0;
      case DIM_SUB:
        return dim_sub.count >= 0;
      case SCENE_SUB:
        return scene_sub.count >= 0;
      case SETUP:
        return setup >= 0;
      case LEVEL:
        return level >= 0;
      case REGISTER:
        return scenes.count >= 0;
      case SCENE:
        return current >= 0;
      case LC:
        return mode >= 0;
      case OM:
        return om >= 0;
      case OUTPUT:
        return on >= 0;
      default:
        return false;
    }
  }
  bool controllable(uint16_t g) const {
    return protocol::group(g) && identity && lc_sub.has(g) && on_sub.has(g) && mode >= 0 && om >= 0 &&
           on >= 0;
  }
  bool linked(uint16_t g, uint16_t app) const {
    return controllable(g) && pub_known && pub.address == g && pub.index == app;
  }
  bool can_change(Step step, uint16_t g, uint16_t app) const {
    if (!protocol::group(g) || !identity || mode < 0 || om < 0 || on < 0) return false;
    if (step == PUB)
      return pub_known && pub.address != g &&
             (!pub.address ||
              ((protocol::unicast(pub.address) || protocol::group(pub.address)) && pub.index == app));
    const auto& list = step == LC_SUB ? lc_sub : on_sub;
    return (step == LC_SUB || step == ON_SUB) && list.count >= 0 && list.count < 16 && !list.has(g);
  }
};
struct Binding {
  uint32_t version{0x47520101};
  std::array<uint8_t, 16> network{};
  std::array<std::array<uint8_t, 16>, 2> ids{};
  uint16_t group{}, app{}, address[2]{};
  uint8_t backups{}, elements[6]{};
  Publication original[2]{};
};

// Slots are keyed by the catalog identity, independently of selection and names.
struct Identity {
  uint32_t version{0x220001};
  std::array<uint8_t, 16> network{};
  uint16_t app{}, count{};
  std::array<uint16_t, 16> addresses{};
  std::array<std::array<uint8_t, 16>, 16> ids{};
  Identity() = default;
  Identity(const protocol::Catalog& c, uint16_t key) : network(c.mesh_uuid), app(key), count(c.count) {
    for (int i = 0; i < count; i++) {
      addresses[i] = c.nodes[i].address;
      ids[i] = c.nodes[i].uuid;
    }
  }
  bool operator==(const Identity& b) const {
    return version == b.version && network == b.network && app == b.app && count == b.count &&
           addresses == b.addresses && ids == b.ids;
  }
};
// Reject ambiguous UUIDs. Missing members must never silently shrink a command target.
inline int mapped(const Identity& old, const Identity& current, int i) {
  if (old.version != current.version || old.network != current.network || old.app != current.app ||
      old.count > 16 || i >= old.count || old.ids[i] == std::array<uint8_t, 16>{})
    return -1;
  int result = -1;
  for (int k = 0; k < old.count; ++k)
    if (k != i && old.ids[k] == old.ids[i]) return -1;
  for (int k = 0; k < current.count; ++k)
    if (current.ids[k] == old.ids[i]) {
      if (result >= 0) return -1;
      result = k;
    }
  return result;
}
struct Journal {
  uint16_t number{}, pending{}, failed{};
  uint8_t action{};
};
struct Group {
  char name[33]{};
  uint16_t address{};
  uint8_t roles[16]{};  // publication, LC, lighting, scene
  uint16_t lights() const {
    uint16_t mask = 0;
    for (int i = 0; i < 16; ++i)
      if (roles[i] & 4) mask |= 1u << i;
    return mask;
  }
};
struct Backup {
  Publication original{};
  uint8_t element{}, direction{};  // 1 added, 2 removed
};
struct Scene {
  char name[33]{};
  uint16_t number{}, targets{}, owned{};
  bool writable(int node) const { return number > 3 && (owned & (1u << node)); }
};
enum Action : uint8_t { NONE, CREATE, OVERWRITE, DELETE_SCENE, RECALL, DIM };
inline bool allowed(Action a, const Scene& s, const Member& m) {
  if (!s.number || !m.identity || m.scenes.count < 0) return false;
  if (a == RECALL) return m.scenes.has(s.number);
  if (s.number <= 3 || m.setup != 1) return false;
  return a == CREATE ? !m.full && !m.scenes.has(s.number) : s.writable(m.node) && m.scenes.has(s.number);
}
inline bool app_bound(const uint8_t* data, size_t size, uint16_t app) {
  if (!data || size % 3 == 1) return false;
  for (size_t i = 0; i < size; i += 3) {
    if ((protocol::le16(data + i) & 0xfff) == app) return true;
    if (i + 2 < size && protocol::le16(data + i + 1) >> 4 == app) return true;
  }
  return false;
}
struct Link {
  uint32_t seen{}, failures{}, replies{}, average{};
  uint8_t losses{};
  void observe(bool timeout, uint32_t elapsed, uint32_t now) {
    if (timeout) {
      ++failures;
      if (losses < 4) ++losses;
    } else {
      ++replies;
      seen = now;
      losses = 0;
      average = average ? (average * 3 + elapsed) / 4 : elapsed;
    }
  }
  uint32_t deadline() const {
    return std::min<uint32_t>(4000, std::max<uint32_t>(1400, 400 + average * 2) + 500 * losses);
  }
};
struct Event {
  uint32_t at{};
  uint8_t node{}, step{}, result{};
};
struct Operation {
  std::vector<Member> members{2};
  Step step{END}, change{END};
  Action action{NONE};
  uint8_t side{}, element{}, slot{}, probe{}, retries{};
  int requested{-1};
  bool polling{};
  bool completed{}, reply_ok{}, timed_out{};
  bool resume{}, waiting{}, remove{}, preflight{}, failed{}, verify{}, ack{}, restore{};

  Publication before{}, after{};
  uint32_t sent{}, next{}, revision{}, finished{};
  uint16_t address{}, source{}, model{}, destination{}, targets{}, value{};
  uint32_t status{};
  bool busy() const { return step != END; }
  bool scanning() const {
    return step <= OUTPUT && action == NONE && change == END && !verify && !polling;
  }
  bool controlled() const {
    return !members.empty() && std::all_of(members.begin(), members.end(),
                                           [&](const auto& m) { return m.controllable(address); });
  }
};
struct Job : Operation {
  std::array<Link, 16> links{};
  std::array<Event, 32> history{};
  uint32_t events{};
  Journal journal{};
};
}  // namespace esphome::steinel_mesh::groups
