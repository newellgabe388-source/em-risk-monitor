import { CartesianGrid, Line, LineChart as Chart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { day, fmt } from "./ui";

export interface LineDef { key: string; name: string; color: string; dashed?: boolean }
export type Row = { date: string } & Record<string, number | string | null | undefined>;

const time = (iso: string) => Date.parse(`${iso}T00:00:00Z`);

/** Time-series lines on one axis, with a hover read-out, a legend for 2+ lines and a table. */
export default function LineChart({ rows, lines, domain, digits = 1, label }:
  { rows: Row[]; lines: LineDef[]; domain?: [number, number]; digits?: number; label: string }) {
  if (!rows.some((r) => lines.some((l) => r[l.key] != null)))
    return <p className="py-10 text-center text-sm text-muted">No data available.</p>;
  const data = rows.map((r) => ({ ...r, t: time(r.date) }));
  const solid = lines.filter((l) => !l.dashed);
  const first = new Date(data[0].t).getUTCFullYear(), last = new Date(data[data.length - 1].t).getUTCFullYear();
  const step = Math.max(1, Math.ceil((last - first) / 6));
  const ticks: number[] = [];
  for (let y = first + 1; y <= last; y += step) ticks.push(Date.UTC(y, 0, 1));
  // The table shows the last reading of each year, which is enough to read the trend.
  const yearly = rows.filter((r, i) => r.date.slice(0, 4) !== rows[i + 1]?.date.slice(0, 4)).reverse();
  return (
    <div>
      {solid.length > 1 && (
        <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
          {solid.map((l) => <li key={l.key} className="flex items-center gap-1.5">
            <span aria-hidden className="h-0.5 w-4" style={{ background: l.color }} />{l.name}</li>)}
        </ul>)}
      <div className="h-64" role="img" aria-label={label}>
        <ResponsiveContainer>
          <Chart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--color-line)" />
            <XAxis dataKey="t" type="number" domain={["dataMin", "dataMax"]} ticks={ticks} stroke="var(--color-axis)"
              tick={{ fill: "var(--color-muted)", fontSize: 12 }} tickLine={false}
              tickFormatter={(t: number) => String(new Date(t).getUTCFullYear())} />
            <YAxis domain={domain ?? ["auto", "auto"]} width={44} axisLine={false} tickLine={false}
              tick={{ fill: "var(--color-muted)", fontSize: 12 }} />
            <Tooltip isAnimationActive={false} cursor={{ stroke: "var(--color-axis)" }} content={({ active, payload }) => {
              const row = active ? (payload?.[0]?.payload as Row | undefined) : undefined;
              if (!row) return null;
              return (
                <div className="rounded border border-line bg-raised px-3 py-2 text-sm shadow-lg">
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
          </Chart>
        </ResponsiveContainer>
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-muted">Show as table</summary>
        <div className="mt-2 max-h-64 overflow-auto"><table className="w-full">
          <thead><tr><th>Date</th>{lines.map((l) => <th key={l.key} className="num">{l.name}</th>)}</tr></thead>
          <tbody>{yearly.map((r) => <tr key={r.date} className="border-t border-line/60">
            <td className="py-1">{day(r.date)}</td>
            {lines.map((l) => <td key={l.key} className="num">{fmt(r[l.key] as number, digits)}</td>)}</tr>)}</tbody>
        </table></div>
      </details>
    </div>
  );
}
