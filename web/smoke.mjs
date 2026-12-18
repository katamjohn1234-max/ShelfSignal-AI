import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium } from "playwright-core";

const target = new URL(process.argv[2]);
assert(
  ["127.0.0.1", "localhost"].includes(target.hostname) ||
    target.protocol === "https:",
);
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("response", (r) => {
    if (r.status() >= 400 && new URL(r.url()).origin === target.origin)
      errors.push(r.status() + " " + new URL(r.url()).pathname);
  });
  const response = await page.goto(target.origin);
  assert(response.ok() && new URL(page.url()).origin === target.origin);
  await page.getByText("20 records").waitFor();
  const first = JSON.parse(readFileSync("public/snapshot/chain.json"))[0];
  await page.getByPlaceholder("Product or SKU").fill(first.sku_id);
  await page.getByText("1 records", { exact: true }).waitFor();
  await page.getByRole("button", { name: /^Open/ }).first().click();
  await page.locator("fieldset svg polyline").first().waitFor();
  const csv = await page.request.get(
    target.origin + "/snapshot/R1_predictions.csv",
  );
  assert(
    csv.ok() &&
      (await csv.body()).equals(
        readFileSync("public/snapshot/R1_predictions.csv"),
      ),
  );
  const result = await page.request.post(target.origin + "/api", {
    data: { op: "load", store: first.store_id },
    maxRedirects: 0,
  });
  assert(
    result.status() === 401 ||
      (target.hostname === "localhost" && result.status() === 503),
  );
  await page.setViewportSize({ width: 390, height: 844 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  assert.deepEqual(errors, []);
  console.log(
    "Passed replay, search, investigation, chart, CSV, access control and mobile checks.",
  );
} finally {
  await browser.close();
}
