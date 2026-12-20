#include "model_job.h"
#include "vendor_catalog.h"
#include "mesh_protocol.h"
#include "group_protocol.h"
#include "schedule.h"
#include "archive.h"
#include <cassert>
#include <cstdio>
#include <random>
#include <vector>
using namespace esphome::steinel_mesh::protocol;

int main() {
  {
    ReadHealth link;
    for (int i=0;i<8;i++) {
      link.observe_signal(-91);
      link.onoff.add(i<2);
      link.level.add(i<4);
    }
    assert(link.weak_link() && link.prefer_level());
    for (int i=0;i<16;i++) link.onoff.add(true);
    assert(!link.weak_link() && !link.prefer_level());
    for (int i=0;i<16;i++) {link.observe_signal(-60);link.onoff.add(false);}
    assert(!link.weak_link());
    ReadHealth h;
    h.started = UINT32_MAX-9;
    h.complete(4,true,20);
    assert(h.latency[0]==30 && h.samples==1);
    h.complete(4,false,21);
    h.complete(13,false,21);
    assert(h.counts[4].ok==1 && h.counts[4].missed==1 && h.counts[7].missed==1);
    h.counts[4].ok=UINT16_MAX;
    h.complete(4,true,22);
    assert(h.counts[4].ok==32768);
    h.observe_signal(127);
    for(int i=1;i<=20;i++){h.observe_signal(-i);h.complete(1,true,i);}
    assert(h.samples==16 && h.signal_count==8 && h.signal[h.signal_cursor]==-13);
  }
  {
    using J = ModelJob;
    J j{};
    j.token = 7;
    j.phase = J::READ;
    assert(!j.apply(1,7,{1,800}));
    j.observe(1,{2,900});
    assert(!j.apply(2,8,{1,800}) && !j.apply(60002,7,{1,800}));
    assert(!j.apply(2,7,{1,799}) && !j.apply(2,7,{1,20001}));
    assert(j.apply(2,7,{1,800}) && !j.apply(2,7,{1,800}));
    j.observe(3,j.desired);
    assert(j.phase == J::VERIFY);
    j.observe(4,{1,801});
    assert(j.phase == J::MISMATCH && j.before[0] == 2);
    assert(J::valid(J::HSL,{0,65535,0}) && !J::valid(J::HSL,{1,0,65536}));
    assert(!J::valid(J::REGISTER,{}) && !J::valid(J::CLOCK,{0,64,37}));
    j.kind = J::CLOCK;
    j.phase = J::READY;
    assert(j.apply(6,7,{100,64,292}));
    j.set_at = 6;
    j.observe(7,{});
    assert(j.needs_delta());
    j.observe(2000,{292});
    assert(j.phase == J::VERIFY && !j.needs_delta());
    j.observe(3006,{103,64});
    assert(j.phase == J::CONFIRMED);
    j.kind = J::SLOT;
    j.slot = 3;
    j.phase = J::READ;
    J::Values v{2,100,4095,0,12,30,0,127,2,0,1};
    j.observe(4000,v);
    assert(j.phase == J::READ);
    j.observe(4001,{3});
    assert(!j.apply(4002,7,v));
    v[0] = 3;
    assert(j.apply(4002,7,v));
    v[10] = 0;
    assert(!J::valid(J::SLOT,v));
    assert(J::required(J::CLOCK,true) == (TIME_SERVER | TIME_SETUP));
  }
  {
    assert(matching_models(LC | VENDOR_LC | LC_SETUP, LC));
    assert(!matching_models(LC | VENDOR_LC, SENSOR));
    LocalAllocation allocation{};
    std::array<uint8_t,16> uuid{1};
    assert(!allocation.reserve({}));
    for (unsigned block = 1; block <= 127; ++block) {
      assert(allocation.reserve(uuid) && allocation.address == block * 256);
      auto restarted = allocation;
      assert(!restarted.reserve(uuid));
      allocation.address = 0;
    }
    assert(!allocation.reserve(uuid));
    Node n{};
    n.element_count = 2;
    n.elements[0].capabilities = LC;
    assert(lc_properties(n));
    n.elements[1].capabilities = LC_SETUP;
    assert(!lc_properties(n));
    n.elements[1].capabilities = 0;
    n.elements[0].capabilities |= LC_SETUP_UNBOUND;
    assert(possible_functions(n) == F_AUTO);
    n.elements[0].capabilities = LC | LC_SETUP;
    assert(lc_properties(n));
    Catalog migrated{};
    CatalogV1 old{};
    old.count = 1;
    old.nodes[0].scene = 88;
    *static_cast<CatalogV1 *>(&migrated) = old;
    assert(migrated.protected_scene(88) && !migrated.protected_scene(89));
  }
  {
    using namespace esphome::steinel_mesh;
    groups::Identity id;
    id.count=2;id.ids[0][0]=42;id.ids[1][0]=3;
    Archive a;
    a.header(id,16);
    groups::Scene s{"Desk",8,1,1};
    a.scene(s);
    assert(a.complete() && Archive::checksum("123456789")==0xcbf43926);
    auto crc=Archive::checksum(a.bytes);
    std::swap(id.ids[0],id.ids[1]);
    Archive b{a.bytes,true};
    b.header(id,16);b.scene(s);
    assert(b.complete() && !s.owned && s.targets==2);
    id.network[0]=1;
    Archive foreign{a.bytes,true};
    foreign.header(id,16);assert(!foreign.valid);
    a.bytes.pop_back();
    assert(crc!=Archive::checksum(a.bytes));
    id.network[0]=0;
    Archive truncated{a.bytes,true};
    truncated.header(id,16);truncated.scene(s);assert(!truncated.complete());
  }
  {
    setenv("TZ","Europe/Berlin",1);
    tzset();
    auto local=[](time_t t,tm& wall){return localtime_r(&t,&wall)!=nullptr;};
    esphome::steinel_mesh::Schedule s{"Sunday",1,64};
    s.minute=150;
    assert(!s.next(0,local));
    constexpr uint32_t spring=1774742400, fall=1792886400;
    assert(s.next(spring,local)==spring+7*86400+1800);
    assert(s.next(fall,local)==fall+1800);
    assert(s.next(fall+1800,local)==fall+7*86400+5400);
    s.last=fall+1800;
    assert(s.next(fall,local)==fall+7*86400+5400);
    s.solar=1;s.latitude=52520;s.longitude=13405;
    assert(s.solar_minute(171)>145 && s.solar_minute(171)<180);
    s.latitude=89000;
    assert(s.solar_minute(171)==-9999);
    s.enabled=0;assert(!s.next(fall,local));
  }
  {
    namespace g = esphome::steinel_mesh::groups;
    g::Job job;
    job.address = 0xc123;
    auto &left = job.members[0], &right = job.members[1];
    const uint8_t scenes[]{6, 0, 0x11, 0x12}, group_addr[]{0x23, 0xc1};
    assert(left.scenes.parse(scenes, 4, true) && left.scenes.has(6) && left.scenes.has(0x1211));
    assert(!left.scenes.parse(scenes, 3, true) && !left.scenes.has(6));
    assert(!left.lc_sub.parse(scenes, 4));
    assert(left.lc_sub.parse(nullptr, 0) && !left.lc_sub.has(job.address));
    assert(!left.can_change(g::LC_SUB, job.address, 2));
    left.identity = true; left.mode = 0; left.om = 1; left.on = 0;
    assert(left.can_change(g::LC_SUB, job.address, 2));
    assert(!left.can_change(g::ON_SUB, job.address, 2));
    assert(left.lc_sub.parse(group_addr, 2) && left.on_sub.parse(group_addr, 2));
    assert(!left.can_change(g::LC_SUB, job.address, 2));
    const uint8_t motion[]{0x40, 0x08, 100};
    assert(left.motion(2, motion, sizeof motion) && left.sensor == 2);
    assert(!left.can_change(g::PUB, job.address, 2));
    left.pub_known = true;
    left.pub = {0xc234, 2, true, 6, 3, 5};
    assert(left.can_change(g::PUB, job.address, 2) && !left.can_change(g::PUB, job.address, 3));
    auto backup = left.pub;
    left.pub = backup.to(job.address, 2);
    assert(left.pub.period == 3 && left.pub.transmit == 5 && left.pub.credential);
    assert(left.linked(job.address, 2) && !job.controlled());
    right = left; right.om = -1;
    assert(!job.controlled() && !right.can_change(g::PUB, job.address, 2));
    right.om = 1;
    assert(job.controlled());
    right.on = -1;
    assert(!job.controlled());
    left.pub = backup;
    assert(left.pub.same(backup) && !left.linked(job.address, 2));
    assert(sizeof(job) < 1024);
  }
  {
    FirmwareVersion version{};
    assert(firmware_version("2.0.1-rc.1", 10, version));
    assert((version.core == std::array<uint16_t,3>{2,0,1}) && version.candidate == 1);
    for (const char *text : {"0.0.0", "2.0.0", "2.0.1-rc.12", "65535.65535.65535"})
      assert(firmware_version(text, std::strlen(text), version));
    for (const char *text : {"", "v2.0.1", " 2.0.1", "+2.0.1", "2.0", "2.0.1 ", "02.0.1",
                             "2.0.01", "2.0.1-rc.0", "2.0.1-rc.01", "2.0.1-rc.",
                             "2.0.1-beta.1", "2.0.1-rc.1x", "2.0.1-rc.65536", "65536.0.1",
                             "2.0.1+build", "2.0.1-rc.1.2", "2.0.1\n"})
      assert(!firmware_version(text, std::strlen(text), version));
    assert(!firmware_version(nullptr, 5, version));
    const char embedded[]={'2','.','0','.','1','\0','x'};
    assert(!firmware_version(embedded,sizeof(embedded),version));
    const auto newer=[](const char *target,const char *current) {
      return newer_stable_firmware(target,std::strlen(target),current,std::strlen(current));
    };
    assert(newer("2.0.1","2.0.1-rc.1") && newer("2.0.1","2.0.1-rc.12"));
    assert(newer("2.0.2","2.0.2-rc.1"));
    assert(newer("2.0.2","2.0.1-rc.1") && newer("2.1.0","2.0.1-rc.1"));
    assert(newer("2.0.0","1.9.2") && newer("2.0.1","2.0.0"));
    assert(!newer("2.0.0","2.0.1-rc.1") && !newer("2.0.1","2.0.1"));
    assert(!newer("2.0.1","2.0.2-rc.1") && !newer("2.0.1-rc.2","2.0.1-rc.1"));
    assert(!newer("2.0.2","invalid") && !newer("invalid","2.0.1-rc.1"));
  }
  {
    esphome::steinel_mesh::protocol::PendingControls controls;
    controls.begin(5,0,1000);
    assert(controls.has(5) && !controls.observe(5,0,2000,2000));
    controls.ready(5,3000);
    assert(!controls.observe(5,0,2999,3100));
    assert(!controls.observe(5,1,3100,3100));
    assert(controls.observe(5,0,3200,3200) && !controls.has(5));
    assert(!controls.changed);
    assert(!controls.observe(3,400,3100,3200));
    controls.begin(3,500,4000);controls.begin(3,600,5000);
    controls.ready(3,6000);
    assert(!controls.observe(3,500,6100,6100));
    assert(controls.observe(3,600,6200,6200));
    assert(controls.changed == 8 && controls.previous[0] == 400 && controls.readback[0] == 600);
    controls.changed = 0;
    controls.begin(4,100,6200); controls.ready(4,6201);
    assert(controls.observe(4,100,6201,6202) && !controls.changed);
    controls.begin(4,100,6203); controls.ready(4,6204);
    assert(controls.observe(4,100,6205,6205) && controls.changed == 16);
    controls.changed = 0;
    controls.begin(4,200,6300); controls.ready(4,6301);
    assert(controls.observe(4,100,6400,67000) && !controls.changed);
    controls.begin(0,1,0xFFFFFF00);controls.ready(0,0xFFFFFFF0);
    assert(controls.observe(0,1,10,10));
    controls.begin(2,0,1000);controls.ready(2,2000);
    assert(!controls.observe(2,-1,0,61999));
    assert(controls.observe(2,-1,0,62000));
    assert(!controls.has(6) && !controls.changed);
  }
  StateTrace trace;
  uint8_t value=1;
  trace.record(0,2,3,StateTrace::RESPONSE,0x8294,0x8291,0,3,0,0,1,1,1,1,&value,1);
  assert(trace.count==0);
  trace.start(0,1);
  for (uint32_t i=0; i<40; ++i)
    trace.record(i,2,3,StateTrace::RESPONSE,0x8294,0x8291,0,3,0,0,1,1,1,1,&value,1);
  assert(trace.count==32 && trace.entry(0).at==8 && trace.entry(0).sequence==9 && trace.running);
  value=0;
  trace.record(40,2,3,StateTrace::SEND,0x8293,0x8293,0,14,0,9,1,1,1,1,&value,1);
  assert(trace.running);
  trace.record(41,2,3,StateTrace::RESPONSE,0x8294,0x8291,0,3,0,0,1,1,1,0,&value,1);
  assert(trace.running && trace.sequence==42);
  trace.record(42,5,6,StateTrace::RESPONSE,0x8294,0x8291,0,3,0,0,1,1,1,0,&value,1);
  assert(trace.entry(trace.count-1).node==5 && trace.sequence==43);
  for (uint32_t i=0; i<16; ++i)
    trace.record(43+i,2,3,StateTrace::RESPONSE,0x8294,0x8291,0,3,0,0,1,0,1,1,&value,1);
  assert(trace.running && trace.entry(31).at==58);
  trace.stop(59);
  const auto sequence=trace.sequence;
  trace.record(59,2,3,StateTrace::RESPONSE,0x8294,0x8291,0,3,0,0,1,1,1,0,&value,1);
  assert(trace.sequence==sequence);
  trace.clear(); assert(trace.count==0 && !trace.running && trace.id==0);
  trace.start(0xFFFFFFF0,2);
  trace.record(10,5,6,StateTrace::SEND,0x8202,0x8202,0,7,1,9,0,1,0,1,&value,1);
  assert(trace.entry(0).at-trace.started_at==26);
  assert(trace.active(0xFFFFFFF0+179999U));
  assert(!trace.active(0xFFFFFFF0+180000U) && trace.expired);
  assert(trace.stopped_at-trace.started_at==StateTrace::DURATION_MS);
  trace.start(1000,3);
  trace.wait(1000,3,StateTrace::ACCESS_BUSY,5,0x8201,0);
  trace.wait(2000,3,StateTrace::ACCESS_BUSY,5,0x8201,0);
  assert(trace.count==1);
  trace.wait(2200,3,0,0,0,0);
  assert(trace.count==2 && trace.entry(0).flags==StateTrace::ACCESS_BUSY && trace.entry(1).flags==0);
  std::printf("Command trace: %zu B with allocated buffer, disabled by default, all-node streaming and bounded lifetime passed\n",sizeof(trace)+decltype(trace.entries)::BYTES);
  assert(std::strcmp(product_name(0x0563, 0x1B1B), "L 830 SC") == 0);
  assert(std::strcmp(product_name(0x0563, 0x1E74), "L 820 SC") == 0);
  assert(std::strcmp(product_name(0x0563, 0x1DCE), "NightmatIQ Plus") == 0);
  assert(std::strcmp(product_name(0x0563, 0x1DE0), "IS 180") == 0);
  assert(std::strcmp(product_name(0x0563, 0x1E79), "L 810 SC") == 0);
  assert(std::strcmp(product_name(0x0563, 0x1E7E), "L 840 SC") == 0);
  assert(std::strcmp(product_name(0x0563, 0x1EBA), "L 840 C") == 0);
  assert(std::strcmp(product_name(0x0563, 0x1EBD), "L 810 C") == 0);
  assert(std::strcmp(product_name(0x0563, 0x1F27), "L 42 SC") == 0);
  assert(!*product_name(0, 0x1DE0) && !*product_name(0x0563, 0xFFFF));
  assert(!*product_name(0, 0x1B1B) && !*product_name(0, 0x1E74));
  uint8_t major = 0, minor = 0, patch = 0;
  assert(firmware_from_vid(0x0563, 0x1DE0, 0x0883, major, minor, patch));
  assert(major == 1 && minor == 2 && patch == 3);
  assert(firmware_from_vid(0x0563, 0x1E79, 0x0841, major, minor, patch));
  assert(major == 1 && minor == 1 && patch == 1);
  assert(!firmware_from_vid(0x0563, 0x1DCE, 0x0841, major, minor, patch));
  assert(!firmware_from_vid(0, 0x1DE0, 0x0883, major, minor, patch));
  assert(!firmware_from_vid(0x0563, 0x1DE0, 0xFFFF, major, minor, patch));
  assert(firmware_from_vid(0x0563, 0x1B1B, 0x0883, major, minor, patch));
  assert(major == 1 && minor == 2 && patch == 3);
  assert(firmware_from_vid(0x0563, 0x1E74, 0x0841, major, minor, patch));
  assert(!firmware_from_vid(0x0563, 0, 0x0841, major, minor, patch));
  assert(!firmware_from_vid(0x0563, 0x1E74, 0, major, minor, patch));
  assert(composition_allows(false, false) && composition_allows(true, true));
  assert(!composition_allows(true, false));
  assert(stale_interval(1) == 180000 && stale_interval(112) == 474400);
  SensorReadings readings;
  const uint8_t raw[]={1,2,3,4,5,6,7,8,9,10};
  assert(readings.store(0,{0x004E,raw,3},1000));
  assert(readings.store(1,{0x004E,raw,3},1001) && readings.count == 2);
  assert(readings.store(0,{0x004E,raw,10},1002) && readings.count == 2);
  assert(readings.values[0].length == 10 && readings.values[0].raw[7] == 8);
  assert(readings.store(0,{0x004E,nullptr,0},1003));
  assert(readings.values[0].length == 0 && readings.values[0].raw[0] == 0);
  for(uint16_t i=0;i<6;++i) assert(readings.store(2,{uint16_t(0x100+i),raw,1},1004));
  assert(!readings.store(3,{0x9999,raw,1},1005) && readings.overflow && readings.count == 8);
  assert(readings.store(1,{0x004E,raw,1},1006) && readings.values[1].seen == 1006);
  assert(!readings.store(8,{0x004E,raw,1},1007));
  assert(!readings.store(0,{0x004E,nullptr,1},1007));
  char revision[17]{};
  const uint8_t version[] = {'1', '.', '2', '.', '3', 0, ' '};
  assert(revision_string(version, sizeof(version), revision) && std::strcmp(revision, "1.2.3") == 0);
  assert(!revision_string(version, 17, revision));
  const uint8_t binary_version[] = {1, 2, 3};
  assert(!revision_string(binary_version, 3, revision));
  unsigned descriptors_seen = 0;
  const uint8_t descriptors[] = {0x4E, 0, 0, 0, 0, 0, 0, 0, 0x42, 0, 0, 0, 0, 0, 0, 0};
  assert(sensor_descriptors(descriptors, sizeof(descriptors), [&](uint16_t property) {
    assert(property == 0x4E || property == 0x42); ++descriptors_seen;
  }) && descriptors_seen == 2);
  descriptors_seen = 0;
  assert(!sensor_descriptors(descriptors, 15, [&](uint16_t) { ++descriptors_seen; }) && descriptors_seen == 0);
  assert(sensor_descriptors(descriptors, 2, [&](uint16_t) { ++descriptors_seen; }) && descriptors_seen == 0);
  Node multiple; multiple.element_count = 2;
  multiple.elements[0].capabilities = ONOFF | SENSOR;
  multiple.elements[1].capabilities = ONOFF | LIGHTNESS | LC | SCENE;
  assert(output_element(multiple) == 1);
  assert(possible_functions(multiple) == 127);
  multiple.nightmatiq = true;
  const auto dusk_functions = F_OUTPUT | F_AUTO | F_THRESHOLD | F_LUX | F_MODE;
  assert(possible_functions(multiple) == dusk_functions);
  assert(!(possible_functions(multiple) & (F_BRIGHTNESS | F_RUN_TIME | F_MOTION)));
  multiple.company_id=0x0563; multiple.product_id=0x1DCE;
  assert(initial_functions(multiple,0) == dusk_functions);
  assert(initial_functions(multiple,255) == dusk_functions);
  multiple.nightmatiq=false;
  assert(initial_functions(multiple,0)==0 && initial_functions(multiple,127)==127);
  multiple.nightmatiq=true;
  multiple.elements[1].capabilities = 0;
  assert(possible_functions(multiple) == (F_OUTPUT | F_LUX));
  assert(initial_functions(multiple,255) == (F_OUTPUT | F_LUX));
  std::array<uint8_t, 16> network{}; network[0] = 1; multiple.uuid[0] = 9;
  const auto stable_identity = node_identity(multiple, network);
  multiple.address = 300;
  assert(node_identity(multiple, network) == stable_identity);
  network[0] = 2; assert(node_identity(multiple, network) != stable_identity);
  uint32_t integer = 99;
  assert(decimal_u32("4294967295", 10, 0, UINT32_MAX, integer) && integer == UINT32_MAX);
  assert(!decimal_u32("4294967296", 10, 0, UINT32_MAX, integer) && integer == UINT32_MAX);
  assert(!decimal_u32("-1", 2, 0, UINT32_MAX, integer));
  assert(!decimal_u32("+1", 2, 0, UINT32_MAX, integer));
  assert(!decimal_u32("1 ", 2, 0, UINT32_MAX, integer));
  assert(!decimal_u32("", 0, 0, UINT32_MAX, integer));
  assert(!decimal_u32("1", 1, 0, 0, integer));
  assert(!decimal_u32("0", 1, 1, 100, integer));
  assert(decimal_u32("0001", 4, 0, 100, integer) && integer == 1);
  assert(unicast(1) && unicast(0x7FFF) && !unicast(0) && !unicast(0x8000));
  assert(group(0xC000) && group(0xFEFF) && !group(0xFFFF) && !group(0xBFFF));
  assert(!deadline_pending(0x80000000U, 0));
  assert(deadline_pending(0xFFFFFFF0U, 20));
  assert(!deadline_pending(20, 20) && !deadline_pending(21, 20));
  assert(!deadline_pending(20, 0xFFFFFFF0U));
  assert(capability(0x1200) == 0 && capability(0x1203) == SCENE);
  assert(capability(0x1206) == SCHEDULER);
  assert(matching_reply(1, 2, 3, 4, 1, 2, 3, 4, true));
  assert(!matching_reply(1, 2, 3, 4, 5, 2, 3, 4, true));
  assert(!matching_reply(1, 2, 3, 4, 1, 5, 3, 4, true));
  assert(!matching_reply(1, 2, 3, 4, 1, 2, 5, 4, true));
  assert(!matching_reply(1, 2, 3, 4, 1, 2, 3, 5, true));
  assert(matching_reply(1, 2, 3, 4, 1, 2, 0, 0, false));
  assert(!matching_reply(1, 2, 3, 4, 1, 2, 3, 5, false));
  assert(!matching_reply(1, 2, 3, 4, 1, 2, 5, 4, false));
  assert(matching_reply(1, 2, 3, 4, 1, 2, 3, 4, false));
  Catalog catalog; catalog.count = 2;
  for (int i = 0; i < 2; ++i) {
    catalog.nodes[i].address = 1 + i * 3; catalog.nodes[i].element_count = 3;
    catalog.nodes[i].uuid[0] = i + 1;
  }
  assert(valid_catalog(catalog));
  catalog.nodes[1].address = 3; assert(!valid_catalog(catalog));
  catalog.nodes[1].address = 0x7FFF; assert(!valid_catalog(catalog));
  catalog.nodes[1].address = 4; catalog.nodes[1].uuid = catalog.nodes[0].uuid;
  assert(!valid_catalog(catalog));
  catalog.nodes[1].uuid[0] = 2; catalog.nodes[1].element_count = 9;
  assert(!valid_catalog(catalog));
  std::array<uint16_t, MAX_GROUPS> groups{}; size_t group_count = 0;
  for (size_t i = 0; i < MAX_GROUPS; ++i) assert(add_group(groups, group_count, 0xC000 + i));
  assert(add_group(groups, group_count, 0xC000));
  assert(!add_group(groups, group_count, 0xC010) && group_count == MAX_GROUPS);
  assert(!add_group(groups, group_count, 0x8000));
  // Format A: ambient illuminance 0x004E, length 3, 25.00 lx.
  const uint8_t lux[] = {0xC4, 0x09, 0xC4, 0x09, 0x00};
  unsigned emitted = 0;
  assert(sensor_records(lux, sizeof(lux), [&](const auto &r) {
    assert(r.property == 0x004E && r.length == 3 && le24(r.value) == 2500); ++emitted;
  }));
  assert(emitted == 1);
  // A valid record followed by malformed data must publish NOTHING.
  const uint8_t truncated[] = {0xC4, 0x09, 0xC4, 0x09, 0, 1};
  emitted = 0; assert(!sensor_records(truncated, sizeof(truncated), [&](const auto &) { ++emitted; }));
  assert(emitted == 0);
  const uint8_t absent[] = {0xFF, 0x4E, 0};
  assert(sensor_records(absent, 3, [&](const auto &r) { assert(r.property == 0x4E && r.length == 0); }));
  const uint8_t b[] = {5, 0x4E, 0, 0xFF, 0xFF, 0xFF};
  assert(sensor_records(b, 6, [&](const auto &r) { assert(le24(r.value) == UNKNOWN_24); }));
  const uint8_t composition_data[] = {0x63,5,0xE0,0x1D,1,0,0,0,0,0,
                                    0,0,2,0,0,0x10,0,0x13,
                                    0,0,1,0,0x0F,0x13};
  std::array<uint16_t, MAX_ELEMENTS> caps{}; uint8_t count = 0;
  assert(composition(composition_data, sizeof(composition_data), caps, count));
  assert(count == 2 && caps[0] == (ONOFF | LIGHTNESS) && caps[1] == LC);
  const auto original = caps;
  assert(!composition(composition_data, sizeof(composition_data) - 1, caps, count));
  assert(caps == original && count == 2);
  const uint8_t lamp_composition[] = {
    0x63,0x05,0x1B,0x1B,0x83,0x88,0x90,0x00,0x01,0x00,
    0,0,15,2,
    0,0,2,0,0,0x10,2,0x10,4,0x10,6,0x10,7,0x10,
    0,0x12,1,0x12,3,0x12,4,0x12,6,0x12,7,0x12,0,0x13,1,0x13,
    0x63,0x05,0x0B,0x10,0x63,0x05,0x0D,0x10,
    0,0,5,4,
    0,0x10,1,0x10,5,0x12,0x0F,0x13,0x10,0x13,
    0x63,0x05,1,0x10,0x63,0x05,4,0x10,0x63,0x05,5,0x10,0x63,0x05,6,0x10,
    0,0,2,1,0,0x11,1,0x11,0x63,0x05,3,0x10,
    0,0,2,0,0,0x11,1,0x11
  };
  assert(composition(lamp_composition, sizeof(lamp_composition), caps, count, true));
  assert(count == 4 && caps[0] == (ONOFF | LIGHTNESS | SCENE | SCHEDULER | SCENE_SETUP | TIME_SERVER | TIME_SETUP | SCHEDULER_SETUP) &&
         caps[1] == (ONOFF | LC | LC_SETUP) && caps[2] == SENSOR && caps[3] == SENSOR);
  assert(composition(lamp_composition, sizeof(lamp_composition), caps, count, true, true));
  assert(count == 4 &&
         caps[1] == (ONOFF | LC | LC_SETUP | VENDOR_LC) && caps[2] == (SENSOR | VENDOR_SENSOR) && caps[3] == SENSOR);
  auto saved = ModelPage::copy(lamp_composition, sizeof(lamp_composition));
  assert(ModelPage::record(saved, 1, 0x0563, 0x1001, 0, true));
  assert(ModelPage::record(saved, 1, 0xffff, 0x1310, 0, false));
  auto refreshed = ModelPage::copy(lamp_composition, sizeof(lamp_composition), saved);
  assert(refreshed->binding(1, 0x0563, 0x1001, 0) == 1 && refreshed->binding(1, 0xffff, 0x1310, 0) == 0);
  uint8_t changed[sizeof(lamp_composition)];
  std::memcpy(changed, lamp_composition, sizeof(changed));
  ++changed[4];
  refreshed = ModelPage::copy(changed, sizeof(changed), saved);
  assert(refreshed->binding(1, 0x0563, 0x1001, 0) == -1 && refreshed->binding(1, 0xffff, 0x1310, 0) == -1);
  ModelPage page;
  page.length = sizeof(lamp_composition);
  std::memcpy(page.bytes, lamp_composition, page.length);
  unsigned models = 0, extensions = 0;
  page.visit([&](uint8_t index, uint16_t cid, uint16_t mid) {
    ++models;
    if (cid == 0x0563 && mid == 0x1001) { assert(index == 1); ++extensions; }
  });
  assert(models == 31 && extensions == 1);
  assert(vendor_property(7) && !vendor_property(0x24));
  PropertyRead read{1, 200, 15, 7, PropertyRead::SENT};
  const uint8_t status[] = {0xC7, 0x63, 0x05, 7, 0, 0x11, 0x22};
  assert(!read.status(14, status + 3, 4));
  assert(!read.status(15, status + 3, 1));
  assert(!read.status(15, status + 4, 3));
  assert(read.status(15, status + 3, 4) && read.length == 2 && read.bytes[1] == 0x22);
  assert(!read.status(15, status + 3, 2));
  read.state = PropertyRead::SENT;
  assert(read.status(15, status + 3, 2) && read.state == PropertyRead::EMPTY && !read.length);
  PropertyRead standard{3, 500, 101, 0x2E, PropertyRead::VALUE};
  standard.standard = true;
  standard.length = 2;
  standard.bytes[1] = 1;
  assert(standard.can_apply(650,3,101,0x2E,256,65535));
  assert(!standard.can_apply(650,3,101,0x2E,255,1));
  assert(!standard.can_apply(650,3,101,0x2E,256,65536));
  assert(!standard.can_apply(60600,3,101,0x2E,256,1));
  assert(!standard.can_apply(650,3,102,0x2E,256,1));
  assert(!standard.can_apply(650,2,101,0x2E,256,1));
  assert(!lc_writable(0x33,1) && !lc_writable(0x31,201));
  standard.standard = false;
  assert(!standard.can_apply(650,3,101,0x2E,256,1));
  PropertyRead extra{2, 300, 16, 0, PropertyRead::SENT};
  assert(extra.status(16, status, 7) && extra.length == 7);
  assert(lc_width(0x2B)==3 && lc_width(0x2F)==2 && lc_width(0x31)==1 &&
         lc_width(0x33)==4 && lc_width(0x3C)==3 && !lc_width(0x3D));
  const auto lamp_caps = caps;
  assert(!composition(lamp_composition, sizeof(lamp_composition) - 1, caps, count));
  assert(caps == lamp_caps && count == 4);
  // Exercise all payload lengths under AddressSanitizer/UndefinedBehaviorSanitizer.
  std::mt19937 random(0x534D4331);
  for (int i = 0; i < 50000; ++i) {
    std::vector<uint8_t> payload(random() % 385);
    for (auto &byte : payload) byte = random();
    sensor_records(payload.data(), payload.size(), [&](const auto &r) {
      assert(r.value >= payload.data() && r.value + r.length <= payload.data() + payload.size());
    });
    composition(payload.data(), payload.size(), caps, count);
    sensor_descriptors(payload.data(), payload.size(), [](uint16_t) {});
    revision_string(payload.data(), payload.size(), revision);
  }
  std::printf("Protocol tests passed; Catalog=%zu bytes, Node=%zu bytes\n", sizeof(Catalog), sizeof(Node));
}
