import { useState } from "react";
import { type Methodology as Data, useApi } from "./api";
import { day, Failure, fmt, Loading, Panel, pct, Scroll, Sources } from "./ui";
import { useWeights } from "./weights";

function WeightEditor({ data }: { data: Data }) {
  const { weights, setWeights } = useWeights();
  const initial = () => Object.fromEntries(data.categories.map((c) => [c.id, weights?.[c.id] ?? Math.round(c.weight * 100)]));
  const [draft, setDraft] = useState<Record<string, number>>(initial);
  const total = Object.values(draft).reduce((a, b) => a + b, 0);
  return (
    <form onSubmit={(e) => { e.preventDefault(); if (total > 0) setWeights(draft); }}>
      <div className="grid gap-x-8 gap-y-3 sm:grid-cols-2">{data.categories.map((c) => (
        <label key={c.id} className="text-sm">
          <span className="flex justify-between"><span>{c.name}</span><span className="num">{total ? pct(draft[c.id] / total) : "–"}</span></span>
          <input type="range" min={0} max={50} value={draft[c.id]} className="w-full accent-accent"
            onChange={(e) => setDraft({ ...draft, [c.id]: Number(e.target.value) })} />
        </label>))}</div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button disabled={!total} className="field cursor-pointer border-accent disabled:opacity-50">Apply weights</button>
        <button type="button" className="field cursor-pointer" onClick={() => { setWeights(null); setDraft(Object.fromEntries(data.categories.map((c) => [c.id, Math.round(c.weight * 100)]))); }}>Restore defaults</button>
        <span className="text-sm text-muted">{total ? "Always rescaled to 100%. Applies to every page in this browser." : "At least one weight must be above zero."}</span>
      </div>
    </form>
  );
}

export default function Methodology() {
  const { data, error, retry } = useApi<Data>("/api/methodology");
  if (error) return <Failure message={error} retry={retry} />;
  if (!data) return <Loading />;
  const r = data.robustness;
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <h1 className="text-2xl font-semibold xl:col-span-2">Methodology</h1>
      <Panel title="How a score is built">
        <ol className="list-decimal space-y-2 pl-5 text-sm">
          <li>Take the latest actual value of each indicator. Projections are never scored, and values past their age limit count as missing.</li>
          <li>Convert it to 0–100 on a fixed curve, where 100 is high risk.</li>
          <li>Average within each category, then across categories, using the weights below.</li>
          <li>Leave gaps as gaps. A category needs {pct(data.min_category_coverage)} of its weight in data, and a country {pct(data.min_total_coverage)}. The remaining weights are scaled up.</li>
        </ol>
        <p className="mt-3 text-sm text-muted">The weights and curves are illustrative judgements, not estimates. The score is not a default probability, a forecast or a credit rating. Bands ({data.bands.map((b, k) => `${b.label} ${k ? `from ${data.bands[k - 1].max}` : `below ${b.max}`}`).join(", ")}) are for display only.</p>
      </Panel>
      <Panel title="Test your own weights" note="If a conclusion changes when you move these, it depends on opinion more than data.">
        <WeightEditor data={data} />
      </Panel>
      <Panel title="Does the ranking survive a different method?" className="xl:col-span-2"
        note={<>Fixed curves against peer percentiles. Rank correlation: <strong className="text-ink">{fmt(r.spearman, 2)}</strong> (1 = same order). A country whose rank moves a lot is sensitive to the choice of method.</>}>
        <Scroll label="Ranking by two methods"><table className="w-full max-w-xl text-sm">
          <thead><tr className="border-b border-line"><th className="py-2">Country</th><th className="num">Rank, fixed curves (used)</th><th className="num">Rank, peer percentiles</th></tr></thead>
          <tbody>{r.countries.map((c) => <tr key={c.iso3} className="border-b border-line/60"><td className="py-1.5">{c.name}</td><td className="num">{c.rank ?? "–"}</td><td className="num">{c.percentile_rank ?? "–"}</td></tr>)}</tbody></table></Scroll>
      </Panel>
      <Panel title="Indicators, weights and curves" className="xl:col-span-2">
        <Scroll label="Indicators, weights and curves"><table className="w-full min-w-3xl text-sm">
          <thead><tr><th className="py-2 pr-4">Indicator</th><th className="num pr-4">Weight in category</th><th className="pr-4">Curve (value → score)</th><th className="pr-4">Direction</th><th>Why it is included</th></tr></thead>
          {data.categories.map((c) => <tbody key={c.id}>
            <tr className="border-t border-line bg-raised/60"><th colSpan={5} scope="rowgroup" className="px-2 py-1.5 text-ink">{c.name} · {pct(c.active_weight)}</th></tr>
            {c.indicators.map((i) => <tr key={i.id} className="border-t border-line/60 align-top">
              <td className="py-2 pr-4">{i.name}<span className="block text-xs text-muted">{i.unit}{!i.connected && <span className="text-warn"> · ⚠ Not connected</span>}</span></td>
              <td className="num py-2 pr-4">{pct(i.weight)}</td>
              <td className="py-2 pr-4">{i.connected ? i.points.map(([v, s]) => `${v} → ${s}`).join(", ") : "–"}</td>
              <td className="py-2 pr-4">{i.direction}</td><td className="py-2 text-muted">{i.why}</td></tr>)}</tbody>)}
        </table></Scroll>
      </Panel>
      <Panel title="Data sources" className="xl:col-span-2" note={`Status as of the last refresh, ${day(data.sources[0]?.last_attempt ?? null)}.`}><Sources rows={data.sources} /></Panel>
    </div>
  );
}
