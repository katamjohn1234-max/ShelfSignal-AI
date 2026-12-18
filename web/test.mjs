import { PGlite } from "@electric-sql/pglite";
import { PGLiteSocketServer } from "@electric-sql/pglite-socket";
import { chromium } from "playwright-core";
import { spawn } from "node:child_process";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { simulate, operational } from "./app/shared.ts";
const read = (file) =>
  JSON.parse(readFileSync("public/snapshot/" + file + ".json"));
const index = read("index"),
  chain = read("chain"),
  store = index.stores[0].store_id,
  sku = chain[0].sku_id;
const s = simulate(chain, 5, 80, 15, index.dates.length);
assert.equal(s.incidents.length, index.scenario.incidents);
assert.ok(Math.abs(s.net - index.scenario.net) < 0.01);
const pool = read(store).filter((x) => x.date === index.dates[0]);
const q = operational(
  pool,
  [{ day: index.dates[0], sku: pool[0].sku_id, status: "resolved" }],
  index.dates[0],
);
assert.equal(q.length, 19);
assert(!q.includes(pool[0]));
const db = await PGlite.create();
const server = new PGLiteSocketServer({
  db,
  host: "127.0.0.1",
  port: 55438,
  maxConnections: 5,
});
await server.start();
const token = randomBytes(32).toString("hex");
const env = {
  ...process.env,
  DATABASE_URL: "postgres://postgres@127.0.0.1:55438/postgres",
  MANAGER_TOKEN: token,
  CRON_SECRET: randomBytes(32).toString("hex"),
};
const url = "http://127.0.0.1:3188";
let child, browser;
try {
  await new Promise((ok, fail) =>
    spawn(process.execPath, ["migrate.mjs"], {
      env,
      stdio: "inherit",
      timeout: 20000,
    }).on("exit", (code) =>
      code === 0 ? ok() : fail(Error("Migration failed")),
    ),
  );
  async function startApp() {
    child = spawn(
      process.execPath,
      [
        "node_modules/next/dist/bin/next",
        "start",
        "-H",
        "127.0.0.1",
        "-p",
        "3188",
      ],
      { env, stdio: "inherit" },
    );
    for (let i = 0; i < 40; i++) {
      try {
        if ((await fetch(url)).ok) break;
      } catch {}
      await new Promise((r) => setTimeout(r, 250));
    }
  }
  await startApp();
  async function post(p, status = 200, key = token) {
    const res = await fetch(url + "/api", {
      method: "POST",
      headers: {
        authorization: "Bearer " + key,
        "content-type": "application/json",
      },
      body: JSON.stringify({ store, sku, ...p }),
    });
    const data = await res.json();
    assert.equal(res.status, status, JSON.stringify(data).slice(0, 120));
    return data;
  }
  await post({ op: "load" }, 401, "invalid");
  const batch = {
    op: "batch",
    supplier: "Example",
    batch: "test",
    made: "2024-01-01",
    received: "2024-02-01",
    expiry: "2024-03-01",
    qty: 5,
    available: 3,
    cost: 10,
    price: 15,
  };
  await post({ ...batch, expiry: "" }, 400);
  const a = await post(batch);
  assert.equal(a.batches[0].sellable, 0);
  await post(batch, 400);
  await post({ op: "alert", id: a.batches[0].alert, state: "Acknowledged" });
  assert.equal((await post({ op: "load" })).batches[0].state, "Acknowledged");
  await post(
    { op: "adjust", id: a.batches[0].id, operator: "QA", removed: 4 },
    400,
  );
  assert.equal(
    (
      await post({
        op: "adjust",
        id: a.batches[0].id,
        operator: "QA",
        removed: 3,
      })
    ).adjustments.length,
    1,
  );
  await post({ op: "limits", early: 35, soon: 14, urgent: 5 });
  await post({ op: "demo" });
  const audit = {
    op: "audit",
    day: index.dates[0],
    status: "resolved",
    finding: "Misplaced",
    operator: "QA",
    notes: "",
    action: "",
    shelf: 0,
    backroom: 1,
    rank: 999,
  };
  for (const r of pool.slice(0, 20)) await post({ ...audit, sku: r.sku_id });
  await post({ ...audit, sku: pool[20].sku_id }, 400);
  assert.equal(
    (await post({ op: "load" })).logs.find((r) => r.sku === pool[0].sku_id)
      .rank,
    1,
  );
  assert.equal((await fetch(url + "/api")).status, 401);
  assert.equal(
    (
      await fetch(url + "/api", {
        headers: { authorization: "Bearer " + env.CRON_SECRET },
      })
    ).status,
    200,
  );
  console.log("PostgreSQL, cron and model parity passed");
  await new Promise((resolve) => {
    child.once("exit", resolve);
    child.kill();
  });
  await startApp();
  const persisted = await post({ op: "load" });
  assert.equal(persisted.logs.length, 20);
  assert.equal(persisted.adjustments.length, 1);
  assert.equal(persisted.batches.length, 7);
  assert.equal(persisted.batches.filter((b) => b.demo && b.alert).length, 5);
  console.log(
    "Audit, stock, alert and reconciliation persistence after app restart passed",
  );
  browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage();
  page.setDefaultTimeout(8000);
  const errors = [];
  page.on("pageerror", (e) => {
    errors.push(e);
    console.error(e.message);
  });
  await page.goto(url);
  await page.getByText("20 records").waitFor();
  const search = page.getByPlaceholder("Product or SKU");
  await search.fill(pool[0].sku_id);
  await page.getByText("1 records", { exact: true }).waitFor();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByText("Export CSV").first().click(),
  ]);
  assert(readFileSync(await download.path(), "utf8").includes(pool[0].sku_id));
  await search.fill("");
  const category = page.getByLabel("Category");
  await category.selectOption({ index: 1 });
  assert((await page.locator("tbody tr").count()) > 0);
  await category.selectOption({ index: 0 });
  await page.locator("summary").first().click();
  await page.getByPlaceholder("Manager key").fill(token);
  await page.getByText("Unlock").click();
  await page.getByText("Sign out").waitFor();
  for (const [i, selector] of [
    "table",
    "svg",
    "table",
    "table",
    "table",
    "details",
    "form",
    "details",
  ].entries()) {
    await page.locator("nav button").nth(i).click();
    await page
      .locator("fieldset " + selector)
      .first()
      .waitFor();
    await page.locator("fieldset:not([disabled])").waitFor();
  }
  await page.getByText("Synthetic demo only").click();
  await page.getByText("6 records").waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  assert.deepEqual(errors, []);
  console.log("Eight pages and mobile expiry view passed");
} finally {
  await browser?.close();
  child?.kill();
  await server.stop();
  await db.close();
}
