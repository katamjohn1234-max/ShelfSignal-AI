import postgres from "postgres";
import { timingSafeEqual, createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { z } from "zod";
import { statuses, findings, Row } from "../shared";
const str = z.string().trim().min(1).max(120);
const count = z.coerce.number().int().min(0).max(100000000);
const id = count.positive();
const cash = z.coerce.number().nonnegative().max(99999999);
const schema = z.discriminatedUnion("op", [
  z.object({ op: z.literal("load") }),
  z.object({
    op: z.literal("audit"),
    day: z.iso.date(),
    sku: str,
    operator: str,
    status: z.enum(statuses),
    finding: z.enum(findings),
    shelf: count,
    backroom: count,
    notes: z.string().max(2000),
    action: z.string().max(500),
  }),
  z.object({
    op: z.literal("batch"),
    sku: str,
    supplier: str,
    batch: str,
    made: z.iso.date(),
    received: z.iso.date(),
    expiry: z.iso.date(),
    qty: id,
    available: count,
    cost: cash,
    price: cash,
  }),
  z.object({
    op: z.literal("alert"),
    id,
    state: z.enum(["Acknowledged", "Resolved"]),
  }),
  z.object({ op: z.literal("adjust"), id, removed: id, operator: str }),
  z.object({ op: z.literal("demo"), sku: str }),
  z.object({
    op: z.literal("limits"),
    early: id.max(3650),
    soon: id,
    urgent: id,
  }),
]);
const digest = (s: string) => createHash("sha256").update(s).digest();
let db: ReturnType<typeof postgres>;
const snapshot = async (name: string) =>
  JSON.parse(
    await readFile(
      process.cwd() + "/public/snapshot/" + name + ".json",
      "utf8",
    ),
  );
const error = (message: string, status = 400) =>
  Response.json({ error: message }, { status });
export async function POST(req: Request) {
  const token = process.env.MANAGER_TOKEN,
    url = process.env.DATABASE_URL;
  if (!url || !token || token.length < 32)
    return error(
      "Configure DATABASE_URL and MANAGER_TOKEN on the server.",
      503,
    );
  if (
    !timingSafeEqual(
      digest(req.headers.get("authorization") || ""),
      digest("Bearer " + token),
    )
  )
    return error("Invalid manager key.", 401);
  try {
    const body = await req.json(),
      store = body.store;
    const index = await snapshot("index");
    if (!index.stores.some((x: Row) => x.store_id === store))
      return error("Unknown store");
    const parsed = schema.safeParse(body);
    if (!parsed.success) return error("Check all fields and numeric ranges.");
    const p = parsed.data;
    if ("sku" in p && !index.products.some((x: Row) => x.sku_id === p.sku))
      return error("Unknown SKU");
    let payload: Row = p;
    if (p.op === "audit") {
      const r = (await snapshot(store)).find(
        (x: Row) => x.sku_id === p.sku && x.date === p.day,
      );
      if (!r || (statuses.indexOf(p.status) >= 2 && p.finding === findings[0]))
        return error("Select a valid prediction and verified finding.");
      payload = { ...p, rank: r.rank, risk: r.confidence };
    }
    db ??= postgres(url, {
      max: 2,
      prepare: false,
      idle_timeout: 15,
      connect_timeout: 8,
    });
    const [result] =
      await db`select shelf.operate(${store},${JSON.stringify(payload)}::text::jsonb) as value`;
    const counts =
      await db`select store,day::text,count(*)::int as total from shelf.audits group by store,day`;
    return Response.json(
      { ...result.value, counts },
      { headers: { "Cache-Control": "no-store" } },
    );
  } catch (e: any) {
    if (e.code === "23505")
      return error("Duplicate batch for this store and SKU.");
    if (e.code === "23514")
      return error("Check dates, quantities and decreasing thresholds.");
    if (e.code === "P0001")
      return error(
        "Check the daily 20-check limit, receipt date or verified balance.",
      );
    return error(
      "Storage unavailable. Check the database connection and migration.",
      503,
    );
  }
}

export async function GET(req: Request) {
  const key = process.env.CRON_SECRET;
  const url = process.env.DATABASE_URL;
  if (
    !key ||
    key.length < 32 ||
    !timingSafeEqual(
      digest(req.headers.get("authorization") || ""),
      digest("Bearer " + key),
    )
  )
    return error("Unauthorized", 401);
  if (!url) return error("Database unavailable", 503);
  try {
    db ??= postgres(url, {
      max: 2,
      prepare: false,
      idle_timeout: 15,
      connect_timeout: 8,
    });
    await db`select shelf.operate(store,'{"op":"load"}'::jsonb) is not null from shelf.settings order by store`;
    return Response.json(
      { ok: true },
      { headers: { "Cache-Control": "no-store" } },
    );
  } catch {
    return error("Expiry check failed", 503);
  }
}
