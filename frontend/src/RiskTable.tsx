import { useState } from "react";
import { Link } from "react-router-dom";
import type { Market, Num, Overview } from "./api";
import { Change, fmt, Panel, pct, RangeBar, Score, Scroll, Segments, sorted, SortHead, split } from "./ui";

const FIELDS = ["score", "change_30d", "change_12m", "coverage"] as const;
const value = (c: Market, key: string): Num =>
  (FIELDS as readonly string[]).includes(key) ? c[key as typeof FIELDS[number]] : c.categories[key];

/** Every market against every risk factor. Any column can be sorted. */
export default function RiskTable({ data }: { data: Overview }) {
  const [view, setView] = useState("factors");
  const [sort, setSort] = useState({ key: "score", descending: true });
  const factors = view === "factors";
  const [emerging, others] = split(data.countries).map((list) => sorted(list, (c) => value(c, sort.key), sort.descending));
  const column = (key: string, label: string, caption?: string) => <SortHead key={key} name={key} label={label} caption={caption} sort={sort} change={setSort} />;
  const cell = (score: Num, key: string) => <td key={key} className="px-1 py-1"><Score value={score} className="block! py-1.5!" /></td>;
  const line = (c: Market) => {
    const [low, high] = c.rank_range;
    return <tr key={c.iso3} className="group border-b border-line/60">
      <th scope="row" className="pin pr-3 font-medium whitespace-nowrap text-ink">
        <Link className="hover:text-accent hover:underline" to={`/country/${c.iso3}`}>{c.name}</Link></th>
      <td className="px-1.5 py-1 text-center font-semibold tabular-nums">{fmt(c.score)}</td>
      {factors ? <>{data.factors.map((f) => cell(c.categories[f.id], f.id))}
        <td className="px-1.5 text-center"><Change value={c.change_30d} /></td>
        <td className="px-1.5 text-center"><Change value={c.change_12m} />{c.coverage_changed && c.change_12m != null && <sup title="Data availability changed too">*</sup>}</td></>
        : <><td className="px-3 py-1.5"><RangeBar s={c} /></td><td className="px-3 text-center tabular-nums">{low == null || high == null ? "–" : low === high ? low : `${low} to ${high}`}</td>
          <td className="px-1.5 text-center tabular-nums">{pct(c.coverage)}</td></>}
    </tr>;
  };
  return (
    <Panel title="Where the risk comes from" id="factors"
      note={factors ? "Each market scored on six risk factors, from 0 (lower risk) to 100 (higher risk). Select a heading to sort."
        : "How far each score could move if the factor weights changed or the missing data arrived."}
      action={<Segments label="Table view" value={view} options={[["factors", "Risk factors"], ["range", "Uncertainty"]]}
        change={(v) => { setView(v); setSort({ key: "score", descending: true }); }} />}>
      <Scroll label="Risk by market">
        <table className={`w-full text-sm ${factors ? "min-w-[820px] sm:min-w-[980px]" : "min-w-[700px]"}`}>
          <thead><tr className="border-b border-line text-note">
            <th className="pin pr-3 align-top font-semibold text-ink">Market</th>
            {column("score", "Score")}
            {factors ? data.factors.map((f) => column(f.id, f.short, f.covers))
              : <><th className="w-2/5 px-3 align-top font-semibold text-ink">Possible range, 0 to 100</th><th className="px-3 text-center align-top font-semibold text-ink">Possible rank</th></>}
            {factors ? <>{column("change_30d", "30 days", "Change in points")}{column("change_12m", "12 months", "Change in points")}</>
              : column("coverage", "Data available", "Share of the score backed by data")}
          </tr></thead>
          <tbody>{emerging.map(line)}</tbody>
          {factors && <tbody><tr className="text-muted">
            <th scope="row" className="pin pr-3 font-medium">Average</th>
            <td className="px-1.5 py-2.5 text-center tabular-nums">{fmt(data.monitor.average)}</td>
            {data.factors.map((f) => <td key={f.id} className="px-1.5 text-center tabular-nums">{fmt(f.average, 0)}</td>)}
            <td /><td className="px-1.5 text-center"><Change value={data.monitor.average_change_12m} /></td></tr></tbody>}
          {others.length > 0 && <tbody>
            <tr className="border-y border-line"><th scope="rowgroup" colSpan={factors ? data.factors.length + 4 : 5} className="py-2 text-note">
              <span className="sticky left-0">Also covered, not on the {data.classification.short} emerging list and not in the average</span></th></tr>
            {others.map(line)}</tbody>}
        </table>
      </Scroll>
      <p className="mt-3 text-note text-muted">
        {factors ? "A dash means too little data for a score. 30-day changes need the same data on both dates."
          : "The dot is today's score. The thick bar covers 90% of the results when the factor weights vary. The thin line shows what missing data allows. Where ranks overlap, the order of two markets is uncertain."}
        {factors && data.countries.some((c) => c.coverage_changed) && " * Some indicators gained or lost data over the 12 months, which moved part of the score."}</p>
    </Panel>
  );
}
