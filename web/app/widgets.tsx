import { Row } from "./shared";
export const money = (n: number) => "₹" + Math.round(n).toLocaleString("en-IN");
export const pct = (n: number) => (100 * n).toFixed(1) + "%";
export const sum = (rows: Row[], fn: (r: Row) => number) =>
  rows.reduce((s, r) => s + fn(r), 0);
export function Metrics({ items }: { items: Row }) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      {Object.entries(items).map(([k, v]) => (
        <article key={k}>
          <small>{k}</small>
          <strong>{v}</strong>
        </article>
      ))}
    </div>
  );
}
export function Bars({ data }: { data: Row }) {
  const max = Math.max(...Object.values(data).map(Math.abs), 1);
  return (
    <section>
      {Object.entries(data).map(([k, v]) => (
        <div
          key={k}
          className="grid grid-cols-[30%_1fr_auto] gap-3 items-center py-1 text-sm"
        >
          <span>{k}</span>
          <div className="bg-slate-100 rounded">
            <div
              className={
                v < 0 ? "bg-rose-400 h-3 rounded" : "bg-teal-600 h-3 rounded"
              }
              style={{ width: (Math.abs(v) * 100) / max + "%" }}
            />
          </div>
          <b>{v.toLocaleString("en-IN")}</b>
        </div>
      ))}
    </section>
  );
}
export function Grid({
  rows,
  open,
  name = "report",
}: {
  rows: Row[];
  open?: (i: number) => void;
  name?: string;
}) {
  if (!rows.length) return <section>No matching records.</section>;
  const cols = Object.keys(rows[0]);
  function download() {
    const csv = [cols, ...rows.map((r) => cols.map((c) => r[c]))]
      .map((line) =>
        line
          .map((v) => {
            const text = String(v ?? "");
            return (
              '"' +
              (typeof v === "string" && /^\s*[=+@-]/.test(v) ? "'" : "") +
              text.replaceAll('"', '""') +
              '"'
            );
          })
          .join(","),
      )
      .join("\r\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob(["\ufeff", csv], { type: "text/csv" }),
    );
    a.download = name + ".csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  return (
    <section className="p-0!">
      <div className="flex items-center justify-between px-4 py-3">
        <b>{rows.length} records</b>
        <button className="ghost" onClick={download}>
          ↓ Export CSV
        </button>
      </div>
      <div className="overflow-auto max-h-[65vh]">
        <table>
          <thead>
            <tr>
              {open && <th />}
              {cols.map((c) => (
                <th key={c}>{c.replaceAll("_", " ")}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                {open && (
                  <td>
                    <button className="ghost" onClick={() => open(i)}>
                      Open ↗
                    </button>
                  </td>
                )}
                {cols.map((c) => (
                  <td key={c}>{String(r[c] ?? "—")}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
export function Graph({ rows, fields }: { rows: Row[]; fields: string[] }) {
  const height = Math.max(1, ...rows.flatMap((r) => fields.map((k) => r[k])));
  const colors = ["#087f78", "#d48115"];
  return (
    <section>
      <div className="flex justify-between">
        {fields.map((f, j) => (
          <b key={f} style={{ color: colors[j] }}>
            {f} · units
          </b>
        ))}
      </div>
      <svg viewBox="0 0 700 160" className="w-full">
        {[0, 0.5, 1].map((n) => (
          <g key={n}>
            <path d={"M40 " + (140 - 125 * n) + "h650"} stroke="#dce6e6" />
            <text x="0" y={144 - 125 * n} fontSize="12">
              {(n * height).toFixed(1)}
            </text>
          </g>
        ))}
        {fields.map((f, j) => (
          <polyline
            key={f}
            fill="none"
            stroke={colors[j]}
            strokeWidth="2.4"
            points={rows
              .map((r, i) =>
                [
                  40 + (i * 650) / (rows.length - 1),
                  140 - (125 * r[f]) / height,
                ].join(","),
              )
              .join(" ")}
          />
        ))}
        {rows.map((r, i) => (
          <rect
            key={i}
            x={36 + (i * 650) / (rows.length - 1)}
            width={650 / rows.length}
            height={150}
            fill="transparent"
            className="hover:fill-teal-700/10"
          >
            <title>
              {Object.entries(r)
                .map(([k, v]) => k + " " + v)
                .join(" · ")}
            </title>
          </rect>
        ))}
      </svg>
      <small>
        {rows[0]?.date} — {rows.at(-1)?.date}
      </small>
    </section>
  );
}
export function Field({
  name,
  label,
  type = "text",
  value,
  max,
  min = 0,
}: {
  name: string;
  label: string;
  type?: string;
  value?: any;
  max?: any;
  min?: number;
}) {
  return (
    <label>
      {label}
      <input
        name={name}
        type={type}
        required
        min={type === "number" ? min : undefined}
        max={max}
        maxLength={120}
        step={["price", "cost"].includes(name) ? "0.01" : undefined}
        defaultValue={value}
      />
    </label>
  );
}
