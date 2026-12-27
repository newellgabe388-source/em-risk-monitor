import { CartesianGrid, Line, LineChart as Chart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { day, fmt, month, useBands } from "./ui";

export interface LineDef { key: string; name: string; color: string; dashed?: boolean }
export type Row = { date: string } & Record<string, number | string | null | undefined>;

const time = (iso: string) => Date.parse(`${iso}T00:00:00Z`);
const SHORT = 2.2;   // years: a shorter chart has a mark every three months instead of every year

/** Where the date axis has its marks: the first day of a quarter or of a year. */
function marks(start: number, end: number, short: boolean) {
  const first = new Date(start).getUTCFullYear(), last = new Date(end).getUTCFullYear(), out: number[] = [];
  if (short) for (let q = first * 4; q <= last * 4 + 3; q++) out.push(Date.UTC(Math.floor(q / 4), (q % 4) * 3, 1));
  else for (let y = first + 1; y <= last; y += Math.max(1, Math.ceil((last - first) / 6))) out.push(Date.UTC(y, 0, 1));
  return out.filter((t) => t >= start && t <= end);
}

/** Time-series lines on one axis, with a hover read-out, a legend for 2+ lines and a table.
 *  `scores` draws a 0-based risk axis whose grid lines are the limits of the risk bands. `base` marks the level that all lines start from. */
export default function LineChart({ rows, lines, scores, base, digits = 1, label }:
  { rows: Row[]; lines: LineDef[]; scores?: boolean; base?: number; digits?: number; label: string }) {
  const bands = useBands();
  const values = rows.flatMap((r) => lines.map((l) => r[l.key]).filter((v) => typeof v === "number"));
  if (!values.length) return <p className="py-10 text-center text-sm text-muted">No data available.</p>;
  const data = rows.map((r) => ({ ...r, t: time(r.date) }));
  const solid = lines.filter((l) => !l.dashed);
  const start = data[0].t, end = data[data.length - 1].t, short = end - start < SHORT * 365.25 * 864e5;
  const top = Math.min(100, Math.max(70, 10 * Math.ceil(Math.max(...values) / 10 + 0.2)));
  const limits = bands.map((b) => b.max).filter((v) => v < top);
  const room = Math.max(38, 8 + 7.5 * fmt(Math.max(...values.map(Math.abs)), 0).length);   // for the longest number on the axis
  // The last known point of each line gets a dot, so the eye lands on today.
  const ends = solid.flatMap((l) => { const row = data.findLast((r) => (r as Row)[l.key] != null); return row ? [{ l, t: row.t, v: (row as Row)[l.key] as number }] : []; });
  // The table shows the last reading of each year, or of each month for a short chart. That is enough to read the trend.
  const period = (r?: Row) => r?.date.slice(0, short ? 7 : 4), spaced = rows.filter((r, i) => period(r) !== period(rows[i + 1])).reverse();
  return (
    <div>
      {solid.length > 1 && (
        <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {solid.map((l) => <li key={l.key} className="flex items-center gap-1.5">
            <span aria-hidden className="h-0.5 w-4" style={{ background: l.color }} />{l.name}</li>)}
        </ul>)}
      <div className="h-64 print:h-auto" role="img" aria-label={label}>
        <ResponsiveContainer>
          <Chart data={data} margin={{ top: 8, right: scores ? 62 : 10, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--color-line)" />
            <XAxis dataKey="t" type="number" domain={["dataMin", "dataMax"]} ticks={marks(start, end, short)} stroke="var(--color-axis)"
              tick={{ fill: "var(--color-muted)", fontSize: 12 }} tickLine={false}
              tickFormatter={(t: number) => short ? month(new Date(t).toISOString()) : String(new Date(t).getUTCFullYear())} />
            <YAxis domain={scores ? [0, top] : ["auto", "auto"]} ticks={scores ? [0, ...limits, top] : undefined} interval={0} width={room} axisLine={false} tickLine={false}
              tick={{ fill: "var(--color-muted)", fontSize: 12 }} tickFormatter={(v: number) => v.toLocaleString("en-US", { maximumFractionDigits: 2 }).replace("-", "−")} />
            {base != null && <ReferenceLine y={base} stroke="var(--color-axis)" />}
            {/* Each band's name, level with the middle of the band. */}
            {scores && [0, ...limits].map((v, k) => <ReferenceLine key={v} y={(v + (limits[k] ?? top)) / 2} stroke="none"
              label={{ value: bands[k]?.label, position: "right", fill: "var(--color-muted)", fontSize: 12 }} />)}
            <Tooltip isAnimationActive={false} cursor={{ stroke: "var(--color-axis)" }} content={({ active, payload }) => {
              const row = active ? (payload?.[0]?.payload as Row | undefined) : undefined;
              if (!row) return null;
              return (
                <div className="rounded-md border border-line bg-panel px-3 py-2 text-note shadow-[0_8px_24px_rgb(10_20_40/0.16)]">
                  <p className="text-muted">{day(row.date)}</p>
                  {lines.filter((l) => row[l.key] != null).map((l) => (
                    <p key={l.key} className="flex items-center gap-2">
                      <span aria-hidden className="h-0.5 w-3" style={{ background: l.color }} />
                      <strong className="font-semibold">{fmt(row[l.key] as number, digits)}</strong>
                      <span className="text-muted">{l.name}</span>
                    </p>))}
                </div>);
            }} />
            {lines.map((l) => <Line key={l.key} dataKey={l.key} name={l.name} stroke={l.color} strokeWidth={2}
              strokeDasharray={l.dashed ? "5 4" : undefined} dot={false} isAnimationActive={false}
              activeDot={{ r: 4, stroke: "var(--color-panel)", strokeWidth: 2 }} connectNulls={false} />)}
            {ends.map(({ l, t, v }) => <ReferenceDot key={l.key} x={t} y={v} r={4.5} fill={l.color} stroke="var(--color-panel)" strokeWidth={2} />)}
          </Chart>
        </ResponsiveContainer>
      </div>
      <details className="mt-2 text-note">
        <summary className="text-muted hover:text-ink">Show as table</summary>
        <div className="mt-2 max-h-64 overflow-auto" tabIndex={0} role="region" aria-label={`${label}, as a table`}><table className="w-full">
          <thead><tr><th>Date</th>{lines.map((l) => <th key={l.key} className="num">{l.name}</th>)}</tr></thead>
          <tbody>{spaced.map((r) => <tr key={r.date} className="border-t border-line/60">
            <td className="py-1">{day(r.date)}</td>
            {lines.map((l) => <td key={l.key} className="num">{fmt(r[l.key] as number, digits)}</td>)}</tr>)}</tbody>
        </table></div>
      </details>
    </div>
  );
}
