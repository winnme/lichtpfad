import { test } from "node:test";
import assert from "node:assert/strict";
import {
  setting,
  sensor,
  zoneReading,
  compareProfile,
} from "../src/readings.ts";

const lamp = {
  selected: true,
  verified: true,
  available: true,
  address: 2,
  uptime_ms: 202000,
  stale_after_ms: 180000,
  threshold: 2000,
  threshold_seen_ms: 23000,
  run_time: 120000,
  run_time_seen_ms: 21000,
  pending_controls: 0,
};
const light = {
  address: 5,
  property: 78,
  available: true,
  truncated: false,
  length: 3,
  raw: "A08601",
  age_seconds: 179,
};
test("setting_independentAges_convertsLuxAndSeconds", () => {
  assert.deepEqual(setting(lamp, "threshold", 0), {
    kind: "threshold",
    address: 2,
    value: 20,
    age: 179000,
    state: "fresh",
  });
  assert.equal(setting(lamp, "threshold", 1000).state, "stale");
  assert.deepEqual(setting(lamp, "run_time", 0), {
    kind: "run_time",
    address: 2,
    value: 120,
    age: 181000,
    state: "stale",
  });
  assert.equal(setting({ ...lamp, threshold: 0 }, "threshold", 0).value, 0);
  assert.equal(
    setting({ ...lamp, threshold: 0xffffff }, "threshold", 0).state,
    "unknown",
  );
  assert.equal(
    setting({ ...lamp, threshold_seen_ms: 0 }, "threshold", 0).state,
    "unknown",
  );
  assert.equal(
    setting({ ...lamp, pending_controls: 1 }, "threshold", 0).state,
    "pending",
  );
});
test("setting_clockWrap_preservesElapsedTime", () => {
  assert.equal(
    setting(
      { ...lamp, uptime_ms: 50, threshold_seen_ms: 0xffffffce },
      "threshold",
      200,
    ).age,
    300,
  );
});
test("sensor_lux_observesAvailabilityAndAge", () => {
  assert.deepEqual(sensor(lamp, light, 0), {
    address: 5,
    property: 78,
    kind: "lux",
    value: 1000,
    age: 179000,
    state: "fresh",
  });
  for (const change of [{ available: false }, { stale_after_ms: 30000 }])
    assert.equal(sensor({ ...lamp, ...change }, light, 0).state, "stale");
  assert.equal(sensor(lamp, { ...light, available: false }, 0).state, "stale");
  for (const change of [{ selected: false }, { verified: false }])
    assert.equal(sensor({ ...lamp, ...change }, light, 0).state, "unverified");
  assert.equal(sensor(lamp, light, 1000).state, "stale");
  assert.equal(sensor(lamp, { ...light, raw: "000000" }, 0).value, 0);
  assert.equal(sensor(lamp, { ...light, raw: "987f01" }, 0).value, 982);
});
test("sensor_corruptOrUnavailable_hasNoCurrentValue", () => {
  for (const change of [
    { raw: "ffffff" },
    { raw: "1234" },
    { raw: "1g0203" },
    { truncated: true },
    { age_seconds: -1 },
    { property: 999 },
  ]) {
    assert.equal(sensor(lamp, { ...light, ...change }, 0).state, "unknown");
  }
});
test("sensor_motionAndPresence_enforcesWidthsAndReservedValues", () => {
  for (const [property, raw, value] of [
    [66, "00", false],
    [66, "c8", true],
    [66, "c9", undefined],
    [77, "00", false],
    [77, "01", true],
    [77, "02", undefined],
  ]) {
    assert.equal(
      sensor(lamp, { ...light, property, raw, length: 1 }, 0).value,
      value,
    );
  }
});

const zone = {
  members: [
    { address: 2, leader: 5, motion: [4], defaultScene: 3 },
    { address: 6, leader: null, motion: [8], defaultScene: 3 },
  ],
  profiles: [{ address: 2, scene: 3, lux: 20, seconds: 120 }],
};
test("zoneReading_missingLeader_neverUsesOtherLux", () => {
  const move = { ...light, property: 66, length: 1, address: 4, raw: "00" };
  const a = { ...lamp, sensors: [light, move] };
  const b = {
    ...lamp,
    address: 6,
    sensors: [
      { ...light, address: 9 },
      { ...move, address: 8 },
    ],
  };
  const read = (devices) => zoneReading(zone, devices, 0);
  assert.equal(read([a, b]).lux.value, 1000);
  assert.equal(read([a, b]).motion, false);
  assert.equal(read([b]).lux, undefined);
  assert.equal(read([b]).motion, undefined);
  assert.equal(read([{ ...a, verified: false }, b]).lux, undefined);
  assert.equal(
    read([{ ...a, sensors: [{ ...move, raw: "01" }] }]).motion,
    true,
  );
  assert.equal(zoneReading(zone, [a, b], 1000).motion, undefined);
  assert.equal(zoneReading(zone, [a, b], 1000).lux, undefined);
});
test("compareProfile_uniqueDefault_checksOnlyFreshSetting", () => {
  const profile = zone.profiles[0];
  const rows = compareProfile(zone, profile, [lamp], 0);
  assert.equal(rows[0].matches, true);
  assert.equal(rows[1].matches, undefined);
  assert.equal(
    compareProfile(zone, profile, [{ ...lamp, threshold: 2100 }], 0)[0].matches,
    false,
  );
  assert.equal(
    compareProfile(zone, profile, [lamp], 1000)[0].matches,
    undefined,
  );
  assert.deepEqual(
    compareProfile(zone, { ...profile, address: 49152 }, [lamp], 0),
    [],
  );
  assert.deepEqual(
    compareProfile(
      { ...zone, profiles: [profile, profile] },
      profile,
      [lamp],
      0,
    ),
    [],
  );
});

test("compareProfile_groupFallback_excludesProductOverrides", () => {
  const group = { address: 49152, scene: 3, lux: 25, seconds: 100 };
  const z = {
    ...zone,
    group: 49152,
    defaultScene: 3,
    profiles: [...zone.profiles, group],
    members: zone.members.map((m) => ({ ...m, defaultScene: null })),
  };
  const devices = [lamp, { ...lamp, address: 6 }];
  const rows = compareProfile(z, group, devices, 0);
  assert.deepEqual(
    rows.map((r) => r.address),
    [6, 6],
  );
  assert.equal(rows[0].matches, false);
  assert.equal(compareProfile(z, z.profiles[0], devices, 0)[0].matches, true);
  assert.deepEqual(
    compareProfile(
      { ...z, profiles: [...z.profiles, group] },
      group,
      devices,
      0,
    ),
    [],
  );
  assert.equal(compareProfile(z, group, [lamp], 0)[0].matches, undefined);
});
