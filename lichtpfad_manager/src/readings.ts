export interface Measurement {
  address: number;
  property: number;
  length: number;
  raw: string;
  truncated: boolean;
  available: boolean;
  age_seconds: number;
}
export interface Product {
  name: string;
  address: number;
  selected: boolean;
  available: boolean;
  verified: boolean;
  output: number;
  threshold: number;
  run_time: number;
  threshold_seen_ms: number;
  run_time_seen_ms: number;
  pending_controls: number;
  uptime_ms: number;
  stale_after_ms: number;
  sensors: Measurement[];
  read_health?: { rssi: number[] };
}

export type Reading = {
  kind: "lux" | "motion" | "threshold" | "run_time" | "other";
  address: number;
  property?: number;
  age?: number;
  value?: number | boolean;
  state: "fresh" | "stale" | "unknown" | "pending" | "unverified";
};
const uint = (n: number, limit = 0xffffffff) =>
  Number.isInteger(n) && n >= 0 && n <= limit;

function reading(
  d: Product,
  item: Omit<Reading, "state">,
  elapsed: number,
  valid: boolean,
  pending = false,
): Reading {
  const age = item.age === undefined ? undefined : item.age + elapsed;
  const state = pending
    ? "pending"
    : item.value === undefined || age === undefined
      ? "unknown"
      : !d.selected || !d.verified
        ? "unverified"
        : valid &&
            d.available &&
            uint(d.stale_after_ms) &&
            age < Math.min(180000, d.stale_after_ms)
          ? "fresh"
          : "stale";
  return { ...item, age, state };
}

export function setting(
  d: Product,
  field: "threshold" | "run_time",
  elapsed: number,
): Reading {
  const seen =
    d[field === "threshold" ? "threshold_seen_ms" : "run_time_seen_ms"];
  const age =
    uint(seen) && seen > 0 && uint(d.uptime_ms)
      ? (d.uptime_ms - seen) >>> 0
      : undefined;
  const value = uint(d[field], 0xfffffe)
    ? d[field] / (field === "threshold" ? 100 : 1000)
    : undefined;
  return reading(
    d,
    { kind: field, address: d.address, age, value },
    elapsed,
    true,
    !!d.pending_controls,
  );
}

export function sensor(d: Product, s: Measurement, elapsed: number): Reading {
  const { address, property } = s;
  const kind =
    property === 78
      ? "lux"
      : property === 66 || property === 77
        ? "motion"
        : "other";
  const age = uint(s.age_seconds) ? s.age_seconds * 1000 : undefined;
  let value: number | boolean | undefined;
  if (
    !s.truncated &&
    typeof s.raw === "string" &&
    /^[0-9a-f]+$/i.test(s.raw) &&
    s.raw.length === s.length * 2
  ) {
    if (kind === "lux" && s.length === 3) {
      const lux = parseInt(
        s.raw.slice(4) + s.raw.slice(2, 4) + s.raw.slice(0, 2),
        16,
      );
      if (lux !== 0xffffff) value = lux / 100;
    }
    if (kind === "motion" && s.length === 1) {
      const raw = parseInt(s.raw, 16);
      if (raw <= (property === 66 ? 200 : 1)) value = raw > 0;
    }
  }
  return reading(
    d,
    { kind, address, property, age, value },
    elapsed,
    s.available,
  );
}

export interface Member {
  address: number;
  name: string;
  defaultScene: number | null;
  motion: number[];
  leader: number | null;
}
export interface Profile {
  address: number;
  scene: number;
  name: string;
  mode: string | null;
  main: number | null;
  base: number | null;
  seconds: number | null;
  baseSeconds: number | null;
  lux: number | null;
  constant: boolean | null;
}
export interface Zone {
  name: string;
  group: number;
  members: Member[];
  profiles: Profile[];
  defaultScene: number | null;
  motionGroups: number[];
  luxGroups: number[];
  controlGroups: number[];
}
export type Value = string | number | boolean;
export interface Field {
  clock?: boolean;
  advanced?: number;
  kind: string;
  label: string;
  field: string;
  value: Value;
  maximum?: number;
  options?: Value[];
  choices?: Record<number, string>;
  affected?: number[];
  targets?: number[];
  scene?: number;
}
export interface Model {
  source: string;
  revision: string;
  fields: Field[];
}
export interface Reference {
  editor?: Model;
  scenes?: { name: string; number: number; members: number[] }[];
  error?: "archive" | "identity";
  revision?: number;
  zones?: Zone[];
}

export function zoneReading(zone: Zone, devices: Product[], elapsed: number) {
  const leader = zone.members.find((m) => m.leader != null);
  function fresh(member: Member, address: number, kind: "lux" | "motion") {
    const d = devices.find((n) => n.address === member.address);
    return d?.sensors
      .filter((s) => s.address === address)
      .map((s) => sensor(d, s, elapsed))
      .filter((r) => r.kind === kind && r.state === "fresh")
      .sort((a, b) => a.age! - b.age!)[0];
  }
  const motion = zone.members.flatMap((m) =>
    m.motion.map((a) => fresh(m, a, "motion")?.value),
  );
  return {
    leader,
    lux: leader ? fresh(leader, leader.leader!, "lux") : undefined,
    motion: motion.some((v) => v === true)
      ? true
      : motion.length > 0 && motion.every((v) => v === false)
        ? false
        : undefined,
  };
}

export function compareProfile(
  zone: Zone,
  p: Profile,
  devices: Product[],
  elapsed: number,
) {
  const member = zone.members.find((m) => m.address === p.address);
  const device = devices.find((d) => d.address === p.address);
  if (
    !member ||
    !device ||
    member.defaultScene == null ||
    p.scene !== member.defaultScene ||
    zone.profiles.filter((q) => q.address === p.address && q.scene === p.scene)
      .length !== 1
  )
    return [];
  return (["threshold", "run_time"] as const).map((field) => {
    const expected = field === "threshold" ? p.lux : p.seconds;
    const r = setting(device, field, elapsed);
    return {
      field,
      expected,
      actual: r.state === "fresh" ? r.value : undefined,
      matches:
        r.state === "fresh" && expected != null
          ? r.value === expected
          : undefined,
    };
  });
}
