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
