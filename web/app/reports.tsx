import { useState } from "react";
import { Grid, Bars, Metrics, money, pct, sum } from "./widgets";
import { Row, simulate } from "./shared";
export function Reports({
  page,
  index,
  chain,
  store,
  day,
  products,
  counts,
  open,
}: {
  page: number;
  index: Row;
  chain: Row[];
  store: string;
  day: string;
  products: Row;
  counts?: Row[];
  open: (s: string) => void;
}) {
  const [days, D] = useState(5),
    [rate, R] = useState(80),
    [cost, C] = useState(15),
    [all, A] = useState(false);
  if (page === 5) {
    const { metrics: m, validation: v } = index;
    return (
      <>
        <Metrics
          items={{
            "Precision @20": pct(v.primary_score),
            "Seven-day rule": pct(index.fixed7.primary_score),
            "Row recall": pct(v.row_recall),
            Ceiling: pct(v.ceiling_precision_at_20),
          }}
        />
        <section>
          <h2>Public validation · 1 Aug – 2 Sep 2026</h2>
          <p>
            Held out {m.validation.join(", ")} · Episode recall{" "}
            {pct(v.episode_recall)} · Brier {m.brier.toFixed(4)} · {m.version} /{" "}
            {m.winner}
          </p>
          <p>Hidden test labels unavailable. Model training stays offline.</p>
        </section>
        <h2>Holdout precision @20 (%)</h2>
        <Bars
          data={Object.fromEntries(
            Object.entries<number>(m.holdout).map(([k, v]) => [k, 100 * v]),
          )}
        />
        {["quality", "groups", "confusion", "reliability", "causality"].map(
          (k) => (
            <details key={k}>
              <summary>{k}</summary>
              <Grid rows={index[k]} name={k} />
            </details>
          ),
        )}
        <details>
          <summary>Model and evaluator output</summary>
          <pre className="overflow-auto">
            {JSON.stringify({ m, v }, null, 2)}
          </pre>
        </details>
        <a href="/snapshot/R1_predictions.csv" download>
          Download official predictions ↓
        </a>
      </>
    );
  }
  if (page === 3) {
    const rows = chain.filter((r) => r.date === day),
      categories: Row = {};
    for (const r of rows) {
      const c = products[r.sku_id].category;
      categories[c] = (categories[c] || 0) + 1;
    }
    const stores = index.stores
      .map((s: Row) => {
        const a = rows.filter((r) => r.store_id === s.store_id);
        return {
          Store: s.store_id,
          City: s.city,
          Format: s.format,
          Alerts: a.length,
          High: a.filter((r) => r.confidence >= 0.8).length,
          Risk: pct(sum(a, (r) => r.confidence) / a.length),
          Margin: Math.round(
            sum(a, (r) => r.confidence * r.mu * 4 * r.unit_margin_inr),
          ),
          Oldest_days: Math.max(...a.map((r) => r.age)),
          Logged: counts
            ? counts.find((r) => r.store === s.store_id && r.day === day)
                ?.total || 0
            : "Private",
        };
      })
      .sort((a: Row, b: Row) => b.Margin - a.Margin);
    return (
      <>
        <h2>Official top 20 · estimated margin in ₹</h2>
        <Grid rows={stores} name="chain" open={(i) => open(stores[i].Store)} />
        <h2>Alerts by category</h2>
        <Bars data={categories} />
      </>
    );
  }
  const rows = chain.filter(
      (r) => r.date <= day && (all || r.store_id === store),
    ),
    span = index.dates.indexOf(day) + 1;
  const calc = (n: number) => simulate(rows, n, rate, cost, span),
    s = calc(days);
  return (
    <>
      <section>
        <h2>
          Hypothetical recovery · {span} days through {day}
        </h2>
        <div className="fields">
          <label>
            Days avoided · {days}
            <input
              type="range"
              min="1"
              max="15"
              value={days}
              onChange={(e) => D(+e.target.value)}
            />
          </label>
          <label>
            Realization · {rate}%
            <input
              type="range"
              value={rate}
              onChange={(e) => R(+e.target.value)}
            />
          </label>
          <label>
            Cost per check (₹)
            <input
              type="number"
              min="0"
              max="1000"
              value={cost}
              onChange={(e) => C(Math.max(0, Math.min(+e.target.value, 1000)))}
            />
          </label>
          <label>
            <input type="checkbox" checked={all} onChange={() => A(!all)} /> All
            stores
          </label>
        </div>
      </section>
      <Metrics
        items={{
          Attempts: rows.length,
          Incidents: s.incidents.length,
          Units: s.units.toFixed(1),
          Revenue: money(s.revenue),
          Gross: money(s.gross),
          Labor: money(rows.length * cost),
          Net: money(s.net),
          "Annualized net": money(s.annual),
        }}
      />
      <h2>Annualized net by days avoided (₹)</h2>
      <Bars
        data={Object.fromEntries(
          [1, 3, 5, 7, 10, 15].map((n) => [
            n + " days",
            Math.round(calc(n).annual),
          ]),
        )}
      />
      <p>
        Repeated alerts count toward labor. Only the first alert per incident
        earns recovery, capped at the next incident. Annualization assumes a
        constant rate.
      </p>
      <Grid
        rows={s.incidents.map((r) => ({
          Date: r.date,
          Store: r.store_id,
          SKU: r.sku_id,
          Product: products[r.sku_id].sku_name,
          Days: r.days,
          Units: r.units.toFixed(3),
          Revenue: money(r.units * r.unit_price_inr),
          Gross: money(r.units * r.unit_margin_inr),
        }))}
        name="recovery"
      />
    </>
  );
}
