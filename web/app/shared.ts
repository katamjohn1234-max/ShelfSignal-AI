export const statuses = [
  "pending",
  "in progress",
  "verified",
  "resolution requested",
  "resolved",
] as const;
export const findings = [
  "Unable to verify",
  "Confirmed missing",
  "Misplaced",
  "Delisted",
  "Item present/false alert",
  "True system OOS",
] as const;
export type Row = Record<string, any>;
export const distance = (a: string, b: string) =>
  (Date.parse(a) - Date.parse(b)) / 86400000;
export function operational(pool: Row[], logs: Row[], day: string) {
  const logged = new Set(logs.filter((x) => x.day === day).map((x) => x.sku));
  const sorted = pool
    .filter((r) => {
      const age = Math.min(
        ...logs
          .filter(
            (x) =>
              x.sku === r.sku_id && x.status === "resolved" && x.day <= day,
          )
          .map((x) => distance(day, x.day)),
      );
      return age !== 0 && !(r.gap >= age && r.since_jump >= age - 1);
    })
    .sort((a, b) => b.margin - a.margin || a.rank - b.rank);
  return [
    ...sorted.filter((r) => logged.has(r.sku_id)),
    ...sorted
      .filter((r) => !logged.has(r.sku_id))
      .slice(0, Math.max(0, 20 - logged.size)),
  ];
}
export function simulate(
  rows: Row[],
  days: number,
  rate: number,
  cost: number,
  span: number,
) {
  const last = new Map<string, Row>(),
    incidents: Row[] = [];
  for (const r of [...rows].sort((a, b) => a.date.localeCompare(b.date))) {
    const key = r.store_id + r.sku_id,
      prev = last.get(key);
    if (!prev || r.gap < distance(r.date, prev.date))
      incidents.push({ ...r, key });
    last.set(key, r);
  }
  let units = 0,
    revenue = 0,
    gross = 0;
  last.clear();
  for (const r of incidents.reverse()) {
    const next = last.get(r.key);
    r.days = next ? Math.min(days, distance(next.date, r.date)) : days;
    r.units = (r.confidence * r.mu * r.days * rate) / 100;
    units += r.units;
    revenue += r.units * r.unit_price_inr;
    gross += r.units * r.unit_margin_inr;
    last.set(r.key, r);
  }
  const net = gross - cost * rows.length;
  return { incidents, units, revenue, gross, net, annual: (net * 365) / span };
}
