import postgres from "postgres";
import { readFileSync } from "node:fs";
if (!process.env.DATABASE_URL) throw Error("Set DATABASE_URL");
const sql = postgres(process.env.DATABASE_URL, { prepare: false, max: 1 });
try {
  await sql.begin((tx) => tx.unsafe(readFileSync("migration.sql", "utf8")));
} finally {
  await sql.end();
}
