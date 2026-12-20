// Compare assigned Connect profiles only. Export settings are not Mesh readbacks.
export const comparisonSections = {
  neighborSettings: ["neighborLevel", "neighborBacklight"],
  lightingSettings: [
    "mainLightLevel",
    "mainLightTime",
    "mainLightImpulse",
    "mainLightBacklight",
    "dimModeDynamic",
    "baseLightLevel",
    "baseLightTime",
    "softStart",
    "softEnd",
  ],
  occupancySettings: ["ecoMode", "kindergartenEnabled", "kindergartenTime"],
  brightnessSettings: [
    "minAmbientLuxLevel",
    "dimThresholdMaxLuxLevel",
    "dimMinLightLevel",
    "dimMaxLightLevel",
    "constantLightingControl",
    "regulatorKiu",
    "regulatorKid",
    "regulatorKpu",
    "regulatorKpd",
    "regulatorAccuracy",
    "constantLightingControlHysteresis",
    "minLightLevel",
    "maxLightLevel",
    "disableOnLightLevel",
  ],
};
const switches = new Set([
  "neighborBacklight",
  "mainLightImpulse",
  "mainLightBacklight",
  "dimModeDynamic",
  "ecoMode",
  "kindergartenEnabled",
  "constantLightingControl",
  "disableOnLightLevel",
]);
type Row = Record<string, unknown>;
type Value = number | boolean;
type Assignment = {
  address: number;
  scene: number;
  identity: string;
  values: Map<string, Value>;
};
export type FieldComparison = {
  address: number;
  scene: number;
  field: string;
  before?: Value;
  current?: Value;
  state: "added" | "removed" | "changed" | "same";
};

function check(ok: unknown): asserts ok {
  if (!ok) throw Error("Incompatible Connect profiles");
}
function uuid(id: unknown) {
  check(
    typeof id === "string" &&
      /^(?:[\da-f]{32}|[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12})$/i.test(id),
  );
  const normalized = id.toLowerCase().replaceAll("-", "");
  check(!/^0+$/.test(normalized));
  return normalized;
}
function integer(value: unknown) {
  check(
    typeof value === "number" &&
      Number.isSafeInteger(value) &&
      value >= 0 &&
      value <= 65535,
  );
  return value;
}
function meshAddress(value: unknown) {
  check(typeof value === "string" && /^[\da-f]{4}$/i.test(value));
  return parseInt(value, 16);
}
function index<K>(rows: unknown, key: (row: Row) => K) {
  check(Array.isArray(rows));
  const result = new Map<K, Row>();
  for (const row of rows) {
    check(row && typeof row === "object" && !Array.isArray(row));
    const k = key(row);
    check(!result.has(k));
    result.set(k, row);
  }
  return result;
}
function extract(json: string) {
  const data = JSON.parse(json.replace(/^\uFEFF/, ""));
  check(data.partial === false);
  const network = uuid(data.meshUUID);
  const s = data.steinel;
  const belongs = (row: Row) => check(uuid(row.networkUuid) === network);
  const nodes = index(data.nodes, (r) => meshAddress(r.unicastAddress));
  const groups = index(data.groups, (r) => meshAddress(r.address));
  index(data.nodes, (r) => uuid(r.UUID));
  const lamps = index(s.nodeInfos, (r) => {
    belongs(r);
    return integer(r.nodeAddress);
  });
  const groupInfo = index(s.groupInfos, (r) => {
    belongs(r);
    return integer(r.groupAddress);
  });
  const profiles = index(s.profiles, (r) => {
    belongs(r);
    return uuid(r.id);
  });
  const settings = Object.entries(comparisonSections).map(([name, fields]) => ({
    fields,
    rows: index(s[name] ?? [], (r) => {
      const id = uuid(r.profileId);
      check(profiles.has(id));
      return id;
    }),
  }));
  // A group-only profile still belongs to the member devices in that group.
  const members = new Map<number, string[]>();
  for (const [address, lamp] of lamps) {
    const group = lamp.groupAddress;
    if (group == null || group === 0) continue;
    const key = integer(group);
    const list = members.get(key) ?? [];
    list.push(
      address +
        "/" +
        uuid(nodes.get(address)?.UUID) +
        "/" +
        uuid(lamp.productId),
    );
    members.set(key, list);
  }
  const assignments = new Map<string, Assignment>();
  check(
    Array.isArray(s.addressProfiles) &&
      s.addressProfiles.length > 0 &&
      s.addressProfiles.length <= 1024,
  );
  for (const link of s.addressProfiles) {
    belongs(link);
    const address = integer(link.address),
      profile = uuid(link.profileId);
    const scene = integer(profiles.get(profile)?.sceneNumber);
    const slot = address + "/" + scene;
    check(!assignments.has(slot));
    let device: string;
    if (address >= 0xc000) {
      check(address < 0xff00 && groups.has(address));
      device =
        uuid(groupInfo.get(address)?.id) +
        "/" +
        (members.get(address) ?? []).sort().join(",");
    } else {
      check(
        address > 0 &&
          address <= 0x7fff &&
          nodes.get(address)?.excluded !== true,
      );
      device =
        uuid(nodes.get(address)?.UUID) +
        "/" +
        uuid(lamps.get(address)?.productId);
    }
    const values = new Map<string, Value>();
    for (const { fields, rows } of settings) {
      const record = rows.get(profile);
      for (const field of fields) {
        const value = record?.[field];
        if (value === null || value === undefined) continue;
        if (switches.has(field)) check(typeof value === "boolean");
        else check(typeof value === "number" && Number.isFinite(value));
        values.set(field, value);
      }
    }
    assignments.set(slot, {
      address,
      scene,
      identity: network + "/" + profile + "/" + device,
      values,
    });
  }
  return assignments;
}

export function compareManufacturer(
  reference: string,
  current: string,
): FieldComparison[] {
  const previous = extract(reference),
    latest = extract(current);
  check(previous.size === latest.size);
  const rows: FieldComparison[] = [];
  for (const [slot, old] of previous) {
    const next = latest.get(slot);
    check(next && next.identity === old.identity);
    for (const field of new Set([
      ...old.values.keys(),
      ...next.values.keys(),
    ])) {
      const before = old.values.get(field),
        current = next.values.get(field);
      rows.push({
        address: old.address,
        scene: old.scene,
        field,
        before,
        current,
        state:
          before === undefined
            ? "added"
            : current === undefined
              ? "removed"
              : before === current
                ? "same"
                : "changed",
      });
    }
  }
  check(rows.length);
  return rows;
}
