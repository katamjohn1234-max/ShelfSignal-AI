"use client";
import { useEffect, useState, useRef } from "react";
import {
  ClipboardList,
  ScanSearch,
  History,
  Building2,
  Calculator,
  Activity,
  PackagePlus,
  CalendarClock,
  Layers3,
} from "lucide-react";
import { Row, operational, statuses, findings } from "./shared";
import { Metrics, Grid, Field, Graph, sum, money, pct } from "./widgets";
import { Stock } from "./stock";
import { Reports } from "./reports";
const pages = [
  "Morning Audit",
  "SKU Investigation",
  "Verification History",
  "Chain Overview",
  "Recovery Simulator",
  "Model & Data Health",
  "Stock Intake",
  "Expiry Monitor",
];
const icons = [
  ClipboardList,
  ScanSearch,
  History,
  Building2,
  Calculator,
  Activity,
  PackagePlus,
  CalendarClock,
];
function useFile(name: string) {
  const [state, set] = useState<Row>({});
  useEffect(() => {
    if (!name) return;
    let active = true;
    fetch("/snapshot/" + name + ".json")
      .then((r) => r.json())
      .then((data) => {
        if (active) set({ name, data });
      })
      .catch(() => {
        if (active) set({ name, error: true });
      });
    return () => {
      active = false;
    };
  }, [name]);
  if (name === state.name && state.error)
    throw Error("Snapshot unavailable. Regenerate web assets.");
  return name === state.name ? state.data : null;
}
export default function Home() {
  const index = useFile("index");
  return index ? (
    <Dashboard index={index} />
  ) : (
    <main>Loading ShelfSignal…</main>
  );
}
function Dashboard({ index }: { index: Row }) {
  const [page, P] = useState(0),
    [store, S] = useState(index.stores[0].store_id),
    [day, D] = useState(index.dates[0]),
    [live, L] = useState(false);
  const [search, Q] = useState(""),
    [cat, C] = useState(""),
    [cause, F] = useState(""),
    [focus, U] = useState(""),
    [status, H] = useState(""),
    [days, T] = useState(90);
  const [data, B] = useState<Row | null>(null),
    [message, M] = useState(""),
    [busy, W] = useState(false);
  const token = useRef(""),
    sequence = useRef(0);
  const file: Row[] = useFile(store) || [],
    history = useFile(page === 1 ? store + "-history" : ""),
    chain = useFile(page === 3 || page === 4 ? "chain" : "");
  async function send(payload: Row, key = token.current) {
    const seq = ++sequence.current;
    W(true);
    M("");
    try {
      const res = await fetch("/api", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + key,
        },
        body: JSON.stringify({ ...payload, store }),
      });
      const result = await res.json();
      if (seq !== sequence.current) return false;
      if (!res.ok) {
        M(result.error);
        return false;
      }
      token.current = key;
      B(result);
      M(payload.op === "load" ? "" : "Saved successfully.");
      return true;
    } catch {
      if (seq === sequence.current)
        M("Connection interrupted. Refresh before retrying.");
      return false;
    } finally {
      if (seq === sequence.current) W(false);
    }
  }
  useEffect(() => {
    if (token.current) void send({ op: "load" });
  }, [store, page]);
  function go(n: number) {
    P(n);
    M("");
    window.scrollTo(0, 0);
  }
  function switchStore(s: string) {
    sequence.current++;
    W(false);
    B(null);
    S(s);
    U("");
    C("");
    F("");
    Q("");
    M("");
  }
  const products = Object.fromEntries(
    index.products.map((r: Row) => [r.sku_id, r]),
  );
  const logs: Row[] = data?.logs.filter((r: Row) => r.day <= day) || [];
  const pool = file
    .filter((r) => r.date === day)
    .map((r): Row => ({
      ...r,
      ...products[r.sku_id],
      cause: r.predicted_type || "uncertain",
      margin: r.confidence * r.mu * 4 * r.unit_margin_inr,
    }));
  const queue =
    live && data
      ? operational(pool, logs, day)
      : pool.filter((r) => r.rank <= 20);
  const visible = queue.filter(
    (r) =>
      (!cat || cat === r.category) &&
      (!cause || cause === r.cause) &&
      (r.sku_id + " " + r.sku_name)
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  const log = (sku: string) => logs.find((r) => r.day === day && r.sku === sku);
  const chosen = pool.find((r) => r.sku_id === focus) || queue[0];
  const records = logs.filter((r) => !status || r.status === status);
  const alerts = data?.batches.filter(
    (r: Row) => !r.demo && r.available && r.state === "New",
  ).length;
  function investigate(sku: string) {
    U(sku);
    go(1);
  }
  function filter(
    label: string,
    values: string[],
    value: string,
    set: (v: string) => void,
  ) {
    return (
      <label>
        {label}
        <select value={value} onChange={(e) => set(e.target.value)}>
          <option value="">All</option>
          {values.map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      </label>
    );
  }
  function detail(r: Row) {
    const saved = log(r.sku_id) || {};
    const rows: Row[] = history
      ? history.dates
          .map((date: string, i: number) => ({
            date,
            ...Object.fromEntries(
              history.fields.map((f: string, j: number) => [
                f,
                history[r.sku_id][i][j],
              ]),
            ),
          }))
          .filter((x: Row) => x.date < day)
          .slice(-days)
      : [];
    return (
      <>
        <select
          aria-label="Investigate SKU"
          value={r.sku_id}
          onChange={(e) => U(e.target.value)}
        >
          {pool.map((x) => (
            <option key={x.sku_id} value={x.sku_id}>
              #{x.rank} · {x.sku_name} / {x.sku_id}
            </option>
          ))}
        </select>
        <Metrics
          items={{
            Risk: pct(r.confidence),
            "On hand": r.stock,
            "Units per day": r.mu.toFixed(2),
            "Zero days": r.gap,
          }}
        />
        <section>
          <h2>{r.cause} · shelf investigation</h2>
          <p>{r.reason}</p>
          <p>
            Stock age {r.age}d · {r.prior_n} reliable days · Normal sale chance{" "}
            {pct(r.q)} · Surprise {r.surprise.toFixed(2)}
          </p>
          <small>
            Conditional on an event · Phantom {pct(r.phantom)} / Misplaced{" "}
            {pct(r.misplaced)} / Delisted {pct(r.delisted)}
          </small>
        </section>
        <label>
          History
          <select value={days} onChange={(e) => T(+e.target.value)}>
            {[30, 60, 90].map((n) => (
              <option key={n} value={n}>
                {n} days
              </option>
            ))}
          </select>
        </label>
        {rows.length > 0 && (
          <>
            <Graph rows={rows} fields={["sales", "expected"]} />
            <Graph rows={rows} fields={["stock"]} />
            <details>
              <summary>
                Daily observations · missing raw counts indicate carry-forward
              </summary>
              <Grid rows={rows} name="history" />
            </details>
          </>
        )}
        {data ? (
          <section>
            <h2>Record verification</h2>
            <form
              key={store + day + r.sku_id + saved.updated}
              className="fields"
              onSubmit={(e) => {
                e.preventDefault();
                void send({
                  op: "audit",
                  sku: r.sku_id,
                  day,
                  ...Object.fromEntries(new FormData(e.currentTarget)),
                });
              }}
            >
              <Field
                name="operator"
                label="Operator alias"
                value={saved.operator}
              />
              {["shelf", "backroom"].map((k) => (
                <Field
                  key={k}
                  name={k}
                  type="number"
                  value={saved[k]}
                  label={k + " count"}
                />
              ))}
              <label>
                Finding
                <select name="finding" defaultValue={saved.finding}>
                  {findings.map((f) => (
                    <option key={f}>{f}</option>
                  ))}
                </select>
              </label>
              <label>
                Status
                <select name="status" defaultValue={saved.status}>
                  {statuses.map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </label>
              <label>
                Action
                <input
                  name="action"
                  maxLength={500}
                  defaultValue={saved.action}
                />
              </label>
              <label>
                Notes
                <textarea
                  name="notes"
                  maxLength={2000}
                  defaultValue={saved.notes}
                />
              </label>
              <button>Save verification</button>
            </form>
          </section>
        ) : (
          <p>Sign in above to record verification.</p>
        )}
      </>
    );
  }
  return (
    <div className="lg:flex min-h-screen">
      <aside className="lg:sticky lg:top-0 lg:h-screen lg:w-64 shrink-0">
        <div className="flex items-center gap-3 py-5 px-3 text-xl font-bold">
          <Layers3 color="#57dfc5" />
          ShelfSignal AI
        </div>
        <nav className="grid grid-cols-2 lg:grid-cols-1 gap-1">
          {pages.map((name, i) => {
            const Icon = icons[i];
            return (
              <button
                key={name}
                className={page === i ? "active" : ""}
                onClick={() => go(i)}
              >
                <Icon size={17} />
                {name}
                {i === 7 && !!alerts && <b>{alerts}</b>}
              </button>
            );
          })}
        </nav>
        <div className="hidden lg:block mt-10 px-3 text-xs text-teal-200">
          SAFFRON RETAIL / RT-01
        </div>
      </aside>
      <main className="min-w-0 grow space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <small>
              {page >= 6
                ? "INVENTORY · " + (data?.today || "IST")
                : "HISTORICAL REPLAY / 2026"}
            </small>
            <h1>{pages[page]}</h1>
          </div>
          <div className="flex flex-wrap gap-3">
            <label>
              Store
              <select
                value={store}
                onChange={(e) => switchStore(e.target.value)}
              >
                {index.stores.map((s: Row) => (
                  <option key={s.store_id} value={s.store_id}>
                    {s.city} · {s.store_id}
                  </option>
                ))}
              </select>
            </label>
            {page < 5 && (
              <label>
                Audit morning
                <select
                  value={day}
                  onChange={(e) => {
                    D(e.target.value);
                    U("");
                    C("");
                    F("");
                  }}
                >
                  {index.dates.map((d: string) => (
                    <option key={d}>{d}</option>
                  ))}
                </select>
              </label>
            )}
          </div>
        </header>
        {data ? (
          <div className="flex justify-between">
            <small>Manager · {alerts} new expiry alerts</small>
            <button
              className="ghost"
              onClick={() => {
                sequence.current++;
                token.current = "";
                B(null);
                W(false);
                L(false);
                M("");
              }}
            >
              Sign out
            </button>
          </div>
        ) : (
          <details open={page === 2 || page >= 6}>
            <summary>Manager sign-in · access records and edits</summary>
            <form
              className="flex gap-2 mt-3"
              onSubmit={(e) => {
                e.preventDefault();
                void send(
                  { op: "load" },
                  String(new FormData(e.currentTarget).get("key")),
                );
              }}
            >
              <input
                aria-label="Manager key"
                placeholder="Manager key"
                name="key"
                type="password"
                required
              />
              <button disabled={busy}>Unlock</button>
            </form>
          </details>
        )}
        {message && (
          <section role="status" className="sticky top-1 z-10">
            {message}
          </section>
        )}
        <fieldset disabled={busy} className="space-y-5 min-w-0">
          {page === 0 && (
            <>
              <Metrics
                items={{
                  "Audit queue": queue.length,
                  "Risk ≥ 80%": queue.filter((r) => r.confidence >= 0.8).length,
                  "4-day margin": money(sum(queue, (r) => r.margin)),
                  "Checks logged": data
                    ? logs.filter((x) => x.day === day).length + "/20"
                    : "Private",
                }}
              />
              <section>
                <label>
                  <input
                    type="checkbox"
                    disabled={!data}
                    checked={live && !!data}
                    onChange={() => {
                      L(!live);
                      F("");
                      C("");
                    }}
                  />{" "}
                  Operational queue ·{" "}
                  {data
                    ? "prioritize margin with resolution cooldown"
                    : "manager sign-in required"}
                </label>
                <p>
                  {live && data
                    ? "Original model ranks remain visible."
                    : "Official risk ranking · Historical readings are stale for live use."}
                </p>
                {pool.some((x) => x.age || x.closed || x.feed < 0.8) && (
                  <p>
                    Check stock age, feed coverage and possible closure before
                    acting.
                  </p>
                )}
                <div className="fields">
                  <label>
                    Search
                    <input
                      placeholder="Product or SKU"
                      value={search}
                      onChange={(e) => Q(e.target.value)}
                    />
                  </label>
                  {filter(
                    "Suspected cause",
                    [...new Set(pool.map((x) => String(x.cause)))],
                    cause,
                    F,
                  )}
                  {filter(
                    "Category",
                    [...new Set(pool.map((x) => String(x.category)))],
                    cat,
                    C,
                  )}
                </div>
              </section>
              <Grid
                name="morning-audit"
                open={(i) => investigate(visible[i].sku_id)}
                rows={visible.map((r) => ({
                  Rank: r.rank,
                  Product: r.sku_name,
                  Risk: pct(r.confidence),
                  Cause: r.cause,
                  Stock: r.stock,
                  Gap: r.gap,
                  Margin: money(r.margin),
                  Status: data ? log(r.sku_id)?.status || "pending" : "Private",
                  SKU: r.sku_id,
                  Reason: r.reason,
                }))}
              />
            </>
          )}
          {page === 1 &&
            (chosen ? detail(chosen) : <p>No candidates loaded.</p>)}
          {page === 2 && data && (
            <>
              {filter("Verification status", [...statuses], status, H)}
              <Grid
                name="verifications"
                rows={records}
                open={(i) => {
                  D(records[i].day);
                  investigate(records[i].sku);
                }}
              />
            </>
          )}
          {page >= 3 && page <= 5 && (chain || page === 5) && (
            <Reports
              page={page}
              index={index}
              chain={chain}
              store={store}
              day={day}
              products={products}
              counts={data?.counts}
              open={(s) => {
                if (s !== store) switchStore(s);
                go(0);
              }}
            />
          )}
          {page >= 6 && data && (
            <Stock
              key={store + page}
              intake={page === 6}
              products={index.products}
              data={data}
              send={send}
            />
          )}
        </fieldset>
      </main>
    </div>
  );
}
