import { useState } from "react";
import { Field, Metrics, Grid, money, sum } from "./widgets";
import { Row } from "./shared";
export function Stock({
  intake,
  products,
  data,
  send,
}: {
  intake: boolean;
  products: Row[];
  data: Row;
  send: (p: Row) => Promise<boolean>;
}) {
  const [sku, setSku] = useState(products[0].sku_id),
    [demo, setDemo] = useState(false);
  const p = products.find((r) => r.sku_id === sku)!;
  const { today, cfg } = data;
  function submit(op: string) {
    return async (e: React.FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const form = e.currentTarget;
      if (await send({ op, sku, ...Object.fromEntries(new FormData(form)) }))
        if (op === "batch" || op === "adjust") form.reset();
    };
  }
  if (intake)
    return (
      <section>
        <h2>Register incoming stock</h2>
        <label>
          SKU · product name
          <select value={sku} onChange={(e) => setSku(e.target.value)}>
            {products.map((r) => (
              <option key={r.sku_id} value={r.sku_id}>
                {r.sku_id} · {r.sku_name}
              </option>
            ))}
          </select>
        </label>
        <form key={sku} className="fields" onSubmit={submit("batch")}>
          <Field name="supplier" label="Supplier name" />
          <Field name="batch" label="Batch number" />
          <Field name="made" label="Manufactured" type="date" max={today} />
          <Field
            name="received"
            label="Received"
            type="date"
            max={today}
            value={today}
          />
          <Field name="expiry" label="Expiry date" type="date" />
          <Field name="qty" label="Received quantity" type="number" min={1} />
          <Field name="available" label="Available quantity" type="number" />
          <Field
            name="cost"
            label="Unit cost (₹)"
            type="number"
            value={p.unit_cost_inr}
          />
          <Field
            name="price"
            label="Selling price (₹)"
            type="number"
            value={p.unit_price_inr}
          />
          <button>Register batch</button>
        </form>
      </section>
    );
  const batches: Row[] = data.batches.filter(
    (r: Row) => r.demo === demo && r.available > 0,
  );
  const expired = batches.filter((r) => r.days <= 0),
    risk = batches.filter((r) => r.days <= cfg.early);
  const alerts = risk.filter((r) => r.state !== "Resolved");
  return (
    <>
      <section>
        <div className="flex flex-wrap justify-between items-center gap-3">
          <label>
            <input
              type="checkbox"
              checked={demo}
              onChange={() => setDemo(!demo)}
            />{" "}
            Synthetic demo only
          </label>
          {demo && (
            <button onClick={() => send({ op: "demo", sku })}>
              Create synthetic examples
            </button>
          )}
          <button className="ghost" onClick={() => send({ op: "load" })}>
            Refresh balances
          </button>
        </div>
        <details>
          <summary>Store warning thresholds</summary>
          <form className="fields" onSubmit={submit("limits")}>
            {["early", "soon", "urgent"].map((k) => (
              <Field
                key={k}
                name={k}
                type="number"
                min={1}
                max={3650}
                label={k + " · days"}
                value={cfg[k]}
              />
            ))}
            <button>Save thresholds</button>
          </form>
        </details>
      </section>
      <Metrics
        items={{
          "Active batches": batches.length,
          "Near-expiry SKUs": new Set(
            risk.filter((r) => r.days > 0).map((r) => r.sku),
          ).size,
          "Expired SKUs": new Set(expired.map((r) => r.sku)).size,
          "Cost at risk": money(sum(risk, (r) => r.available * r.cost)),
        }}
      />
      <h2>Priority alerts · {alerts.length}</h2>
      {alerts.map((r) => (
        <section key={r.id} className="flex flex-wrap items-center gap-3">
          <div className="grow">
            <b>
              {r.sku} / {r.batch} · {r.state}
            </b>
            <p>
              {r.days <= 0
                ? "Expired " +
                  r.expiry +
                  ". Verify and remove from sellable stock."
                : r.days + " days until expiry."}
            </p>
          </div>
          {r.state === "New" && (
            <button
              onClick={() =>
                send({ op: "alert", id: r.alert, state: "Acknowledged" })
              }
            >
              Acknowledge
            </button>
          )}
          <button
            className="ghost"
            onClick={() =>
              send({ op: "alert", id: r.alert, state: "Resolved" })
            }
          >
            Resolve
          </button>
        </section>
      ))}
      <Grid
        name="batches"
        rows={batches.map((r) => ({
          Status:
            r.days <= 0
              ? "🔴 Expired"
              : r.days <= cfg.urgent
                ? "🔴 Urgent"
                : r.days <= cfg.soon
                  ? "🟠 Soon"
                  : r.days <= cfg.early
                    ? "🟡 Watch"
                    : "🟢 Fresh",
          Batch: r.batch,
          Product: products.find((p) => p.sku_id === r.sku)?.sku_name,
          SKU: r.sku,
          Expiry: r.expiry,
          Days: r.days,
          On_hand: r.available,
          Sellable: r.sellable,
          Supplier: r.supplier,
          Manufactured: r.made,
          Received: r.received,
          Quantity: r.qty,
          Cost: r.cost,
          Price: r.price,
        }))}
      />
      {expired.length > 0 && (
        <section>
          <h2>Verify expired stock</h2>
          <form className="fields" onSubmit={submit("adjust")}>
            <label>
              Batch
              <select name="id">
                {expired.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.batch} · {r.sku} · {r.available} left
                  </option>
                ))}
              </select>
            </label>
            <Field
              name="removed"
              type="number"
              label="Verified removal"
              min={1}
            />
            <Field name="operator" label="Operator alias" />
            <button>Approve removal</button>
          </form>
        </section>
      )}
      <h2>Adjustment history</h2>
      <Grid
        name="adjustments"
        rows={data.adjustments.filter((r: Row) => r.demo === demo)}
      />
    </>
  );
}
