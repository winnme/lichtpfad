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

import { checkEdit, hhmm } from "../src/editorCheck.ts";
import { translate, messages } from "../src/managerText.ts";

test("editor_readback_never_confirms_idle_or_missing_evidence", () => {
  const member = { id: 1, verified: 1, lc: [49152] };
  const mesh = {
    revision: 12,
    groups: [["A", 49152, "1234"]],
    members: [member],
  };
  const fields = { index: 0, node: 1, model: 3, action: "apply" };
  const check = (data) => checkEdit("groups", fields, data);
  assert.equal(check(mesh), "confirmed");
  assert.equal(check({ ...mesh, busy: 1 }), "running");
  assert.equal(check({ ...mesh, failed: 1 }), "failed");
  assert.equal(check({ ...mesh, members: [] }), "unknown");
  assert.equal(
    checkEdit("groups", { ...fields, action: "remove" }, mesh),
    "unknown",
  );
  assert.equal(
    checkEdit(
      "groups",
      { ...fields, action: "remove" },
      { ...mesh, members: [{ ...member, lc: null }] },
    ),
    "unknown",
  );
  assert.equal(
    checkEdit(
      "groups",
      { index: 0, action: "save", value: 49152, name: "A", roles: "1234" },
      mesh,
    ),
    "confirmed",
  );
  assert.equal(
    checkEdit(
      "scenes",
      { index: 0, action: "create", value: 33, targets: 3 },
      { ...mesh, definitions: [[0, "A", 33, 3, 1]] },
    ),
    "unknown",
  );
  assert.equal(
    checkEdit(
      "scenes",
      { index: 0, action: "recall", value: 33, targets: 3 },
      { ...mesh, definitions: [[0, "A", 33, 3, 3]] },
    ),
    "unknown",
  );
});
test("schedule_readback_compares_wire_units_and_missing_entries", () => {
  const f = {
    index: 1,
    name: "B",
    enabled: 1,
    days: 127,
    kind: 0,
    slot: 2,
    action: 1,
    solar: 2,
    minute: 490,
    brightness: 99,
    offset: 340,
    lat: 140000,
    lon: 177000,
  };
  const response = {
    items: [[1, ["B", 1, 127, 0, 2, 1, 2, 490, 99, -20, 50000, -3000]]],
  };
  assert.equal(checkEdit("schedules", f, response), "confirmed");
  assert.equal(
    checkEdit("schedules", { ...f, offset: 350 }, response),
    "unknown",
  );
  assert.equal(
    checkEdit("schedules", { index: 1, remove: 1 }, { items: [] }),
    "confirmed",
  );
  assert.equal(checkEdit("schedules", { index: 1, remove: 1 }, {}), "unknown");
  assert.equal(hhmm(490), "08:10");
  assert.equal(hhmm(1439), "23:59");
});
test("administration_all_languages_preserve_control_choices", () => {
  for (const row of Object.values(messages))
    assert.ok(row.length === 4 && row.every((s) => s.trim()));
  for (const lang of ["de", "en", "fr", "pl"]) {
    for (const k of [
      "Mo Tu We Th Fr Sa Su",
      "Device Group Scene",
      "Auto On Off Brightness Scene",
      "Time Sunrise Sunset",
      "Motion LC Light Scene",
    ])
      assert.equal(translate(lang, k).split(" ").length, k.split(" ").length);
  }
  assert.equal(translate("fr", "Manage gateway"), "Gérer la passerelle");
  assert.equal(translate("pl", "Manage gateway"), "Zarządzaj bramką");
});
test("group_control_requires_matching_results_from_every_target", () => {
  const data = {
    revision: 12,
    groups: [["A", 49152, "44"]],
    members: [{ id: 0, verified: 1, result: 1, brightness: 17 }],
  };
  const request = { index: 0, action: "dim", value: 17 };
  assert.equal(checkEdit("groups", request, data), "unknown");
  data.members.push({ ...data.members[0], id: 1 });
  assert.equal(checkEdit("groups", request, data), "confirmed");
  data.members[0].result = -1;
  assert.equal(checkEdit("groups", request, data), "unknown");
});
