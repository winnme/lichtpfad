import { test } from "node:test";
import assert from "node:assert/strict";
import {
  compareManufacturer,
  comparisonSections,
} from "../src/manufacturerComparison.ts";

function fixture() {
  const meshUUID = "1".repeat(32),
    profile = "2".repeat(32);
  const common = { networkUuid: meshUUID };
  return {
    partial: false,
    meshUUID,
    nodes: [{ unicastAddress: "002A", UUID: "3".repeat(32) }],
    groups: [{ address: "C003" }],
    steinel: {
      profiles: [{ ...common, id: profile, sceneNumber: 8 }],
      addressProfiles: [
        { ...common, address: 42, profileId: profile },
        { ...common, address: 0xc003, profileId: profile },
      ],
      nodeInfos: [
        {
          ...common,
          nodeAddress: 42,
          productId: "4".repeat(32),
          groupAddress: 0xc003,
        },
      ],
      groupInfos: [{ ...common, groupAddress: 0xc003, id: "5".repeat(32) }],
      neighborSettings: [
        { profileId: profile, neighborLevel: 12, neighborBacklight: false },
      ],
      lightingSettings: [{ profileId: profile, mainLightTime: 17 }],
      brightnessSettings: [{ profileId: profile, minAmbientLuxLevel: 0 }],
      occupancySettings: [{ profileId: profile, ecoMode: true }],
    },
  };
}
const compare = (a, b) =>
  compareManufacturer(JSON.stringify(a), JSON.stringify(b));
test("Manufacturer profiles compare by assignment, never by order or private metadata", () => {
  const old = fixture(),
    next = fixture();
  next.steinel.addressProfiles.reverse();
  next.steinel.profiles[0].name = "hidden";
  next.nodes[0].other = "hidden";
  const result = compare(old, next);
  assert.equal(new Set(Object.values(comparisonSections).flat()).size, 28);
  assert.equal(result.length, 10);
  assert.ok(result.every((v) => v.state === "same"));
  assert.doesNotMatch(JSON.stringify(result), /hidden|UUID|profileId/);
});
test("Missing, added, changed, false and zero remain distinct", () => {
  const old = fixture(),
    next = fixture();
  next.steinel.neighborSettings[0].neighborLevel = 0;
  next.steinel.neighborSettings[0].neighborBacklight = null;
  next.steinel.lightingSettings[0].mainLightImpulse = false;
  const rows = compare(old, next).filter((v) => v.address === 42);
  assert.deepEqual(
    rows.map((v) => [v.field, v.before, v.current, v.state]),
    [
      ["neighborLevel", 12, 0, "changed"],
      ["neighborBacklight", false, undefined, "removed"],
      ["mainLightTime", 17, 17, "same"],
      ["ecoMode", true, true, "same"],
      ["minAmbientLuxLevel", 0, 0, "same"],
      ["mainLightImpulse", undefined, false, "added"],
    ],
  );
});
test("Reject unrelated mesh, replacement, ambiguous or incomplete assignments and malformed types", () => {
  const old = fixture();
  for (const modify of [
    (d) => {
      d.partial = true;
    },
    (d) => {
      d.meshUUID = "6".repeat(32);
    },
    (d) => {
      d.nodes[0].UUID = "6".repeat(32);
    },
    (d) => {
      d.nodes[0].excluded = true;
    },
    (d) => {
      d.steinel.nodeInfos[0].productId = "7".repeat(32);
    },
    (d) => {
      d.steinel.groupInfos[0].id = "7".repeat(32);
    },
    (d) => {
      d.steinel.nodeInfos[0].groupAddress = 0;
    },
    (d) => {
      d.steinel.profiles[0].sceneNumber++;
    },
    (d) => {
      d.steinel.addressProfiles.pop();
    },
    (d) => {
      d.steinel.occupancySettings[0].ecoMode = 1;
    },
    (d) => {
      d.steinel.neighborSettings[0].neighborLevel = "12";
    },
    (d) => {
      d.steinel.neighborSettings[0].profileId = "8".repeat(32);
    },
    ...[
      "addressProfiles",
      "nodeInfos",
      "groupInfos",
      "profiles",
      "neighborSettings",
    ].map((key) => (d) => d.steinel[key].push(d.steinel[key][0])),
  ]) {
    const fresh = fixture();
    modify(fresh);
    assert.throws(() => compare(old, fresh));
  }
  const different = fixture();
  assert.throws(() =>
    compare(
      old,
      JSON.parse(
        JSON.stringify(different).replaceAll(
          different.meshUUID,
          "6".repeat(32),
        ),
      ),
    ),
  );
  assert.throws(() =>
    compare(
      old,
      JSON.parse(
        JSON.stringify(different).replaceAll("2".repeat(32), "6".repeat(32)),
      ),
    ),
  );
});
