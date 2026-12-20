// Read-only evidence after a single submission. Never infer success from idle alone.
export function checkEdit(
  resource: string,
  f: Record<string, any>,
  data: any,
): string {
  if (resource === "schedules") {
    if (!Array.isArray(data.items)) return "unknown";
    const row = data.items.find((r: any) => r[0] === f.index);
    if (f.remove === 1) return row ? "unknown" : "confirmed";
    const expected = [
      f.name,
      f.enabled,
      f.days,
      f.kind,
      f.slot,
      f.action,
      f.solar,
      f.minute,
      f.brightness,
      f.offset - 360,
      f.lat - 90000,
      f.lon - 180000,
    ];
    return JSON.stringify(row?.[1]) === JSON.stringify(expected)
      ? "confirmed"
      : "unknown";
  }
  if (data.busy) return "running";
  if (data.failed) return "failed";
  if (!data.revision) return "unknown";
  if (resource === "scan")
    return data.revision !== f.revision ? "confirmed" : "unknown";
  function verifiedTargets(mask: number, matches: (m: any) => boolean) {
    if (!mask || !Array.isArray(data.members)) return false;
    for (let id = 0; id < 16; id++) {
      if (!(mask & (1 << id))) continue;
      const m = data.members.find((r: any) => r.id === id);
      if (!m?.verified || m.result !== 1 || !matches(m)) return false;
    }
    return true;
  }
  if (resource === "scenes") {
    if (f.action === "recall")
      return verifiedTargets(
        f.targets,
        (m) => m.current === f.value && m.target === 0,
      )
        ? "confirmed"
        : "unknown";
    const row = data.definitions?.find((r: any) => r[0] === f.index);
    if (!Array.isArray(data.definitions)) return "unknown";
    if (f.action === "discard" || f.action === "delete")
      return !row && data.revision !== f.revision ? "confirmed" : "unknown";
    if (!row || row[2] !== f.value) return "unknown";
    if (f.action === "rename" && row[1] === f.name) return "confirmed";
    if (f.action === "targets" && row[3] === f.targets) return "confirmed";
    if (
      ["create", "continue"].includes(f.action) &&
      row[3] === f.targets &&
      (row[4] & f.targets) === f.targets
    )
      return "confirmed";
    return "unknown";
  }
  const g = data.groups?.[f.index];
  if (!g) return "unknown";
  if (f.action === "forget") return g[1] === 0 ? "confirmed" : "unknown";
  if (f.action === "save")
    return g[0] === f.name && g[1] === f.value && g[2] === f.roles
      ? "confirmed"
      : "unknown";
  if (["dim", "mode"].includes(f.action)) {
    const mask = [...g[2]].reduce(
      (bits, r, i) => (parseInt(r, 16) & 4 ? bits | (1 << i) : bits),
      0,
    );
    return verifiedTargets(mask, (m) =>
      f.action === "dim"
        ? m.brightness === f.value
        : f.value === 0
          ? m.mode === 1 && m.occupancy === 1
          : m.mode === 0 && m.output === Number(f.value === 1),
    )
      ? "confirmed"
      : "unknown";
  }
  const m = data.members?.find((r: any) => r.id === f.node);
  if (!g[1] || !m?.verified || !["apply", "remove"].includes(f.action))
    return "unknown";
  const key = ["publication", "lc", "on", "dim", "receiver"][f.model - 2];
  const v = m[key];
  if (key === "publication" ? !Number.isInteger(v) || v < 0 : !Array.isArray(v))
    return "unknown";
  const matches = key === "publication" ? v === g[1] : v.includes(g[1]);
  return matches === (f.action === "apply") ? "confirmed" : "unknown";
}
export function hhmm(minute: number) {
  return [Math.floor(minute / 60), minute % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
