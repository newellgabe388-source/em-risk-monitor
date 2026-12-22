import { useState } from "react";
import { Link } from "react-router-dom";
import { type GlobalSeries, type Scenario, type ScenarioData, useApi } from "./api";
import { useGlobal } from "./Global";
import { useDebounced, useHoldings } from "./holdings";
import { day, Failure, fmt, Loading, Panel, pct, signed } from "./ui";

const BASIS = {
  measured: ["Measured sensitivity", "Estimated from historical data. The past relationship may not hold."],
  assumed: ["Assumed sensitivity", "Chosen by judgement, not estimated from data. Change it below."],
  mixed: ["Part measured, part assumed", "The exposure is measured. Its effect on asset values is assumed."],
} as const;

/** How the number for one country is worked out, in words. */
const FORMULA: Record<string, string> = {
  dollar_beta: "Change in value = slope × rise in the dollar. The slope comes from up to 60 months of currency changes against the broad dollar index.",
  worst_fall: "Change in value = the currency's largest 63-trading-day fall since 2008 × the share you choose.",
  fuel_trade: "Change in value = net fuel exports (% of GDP) × change in fuel price × assumed effect per 1% of GDP.",
  tilted: "Change in value = −shock × assumed sensitivity × tilt. A category score of 50 takes the average loss, a higher score takes more.",
};

function ImpactBar({ value, low, high, max }: { value: number | null; low?: number | null; high?: number | null; max: number }) {
  if (value == null) return <span className="text-xs text-muted">Not estimated</span>;
  const at = (v: number) => 50 + (v / max) * 50;
  return (
    <div className="relative h-4 min-w-32" aria-hidden>
      <div className="absolute inset-y-0 left-1/2 w-px bg-axis" />
      <div className={`absolute inset-y-1 ${value < 0 ? "rounded-l bg-up" : "rounded-r bg-down"}`}
        style={value < 0 ? { left: `${at(value)}%`, right: "50%" } : { left: "50%", width: `${at(value) - 50}%` }} />
      {low != null && high != null && <div className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-ink" style={{ left: `${at(low)}%`, width: `${at(high) - at(low)}%` }} />}
    </div>
  );
}

const largest = (rows: { impact: number | null; low: number | null; high: number | null }[]) =>
  Math.max(0.01, ...rows.flatMap((r) => [r.impact, r.low, r.high]).map((v) => Math.abs(v ?? 0)));

/** Which live FRED series puts a scenario's shock in scale. */
const SCALE: Record<string, string> = { rates: "DGS10", fuel: "DCOILBRENTEU" };

function Detail({ s, live, change, reset }: { s: Scenario; live?: GlobalSeries; change: (param: string, value: number) => void; reset: () => void }) {
  const max = largest(s.countries);
  const [basis, meaning] = BASIS[s.basis];
  const isDate = s.countries.some((c) => c.driver_date), isMonths = s.countries.some((c) => c.months);
  return (
    <Panel title={s.name} note={s.question}>
      <dl className="mb-4 grid gap-3 text-sm sm:grid-cols-2">
        <div><dt className="text-muted">Treats your holdings as</dt><dd>{s.treats}</dd></div>
        <div><dt className="text-muted">{basis}</dt><dd>{meaning}</dd></div>
        <div className="sm:col-span-2"><dt className="text-muted">How it is calculated</dt><dd>{FORMULA[s.kind]}</dd></div>
      </dl>
      <Params key={s.id} s={s} change={change} reset={reset} />
      {live?.largest_rise && <p className="mb-4 text-sm text-muted">For scale: the largest 12-month rise in the {live.name} since {live.since.slice(0, 4)} was <strong className="font-semibold text-ink">{fmt(live.largest_rise.value, 1)}{live.kind === "percent" ? "%" : " percentage points"}</strong>, in the year to {day(live.largest_rise.date)}. Fetched live from <a className="link" href={live.url} target="_blank" rel="noreferrer">FRED®</a>. It does not change the result.</p>}
      <div className="relative overflow-x-auto"><table className="w-full min-w-2xl text-sm">
        <thead><tr className="border-b border-line"><th className="py-2 pr-4">Country</th><th className="num pr-4">{s.driver}</th>
          <th className="num pr-4">Change in value</th><th className="w-1/4 pr-4"><span className="sr-only">Chart</span></th>{s.has_range && <th className="num pr-4">Range</th>}<th className="num">Effect on portfolio</th></tr></thead>
        <tbody>{s.countries.map((c) => <tr key={c.iso3} className="border-b border-line/60">
          <td className="py-2 pr-4">{c.name}</td>
          <td className="num py-1 pr-4">{fmt(c.driver, s.kind === "dollar_beta" ? 2 : 1)}{isDate && c.driver_date && <span className="block text-xs text-muted">{day(c.driver_date)}</span>}{isMonths && c.months && <span className="block text-xs text-muted">{c.months} months</span>}</td>
          <td className="num pr-4">{c.impact == null ? "–" : `${signed(c.impact)}%`}</td>
          <td className="pr-4"><ImpactBar value={c.impact} low={s.has_range ? c.low : null} high={s.has_range ? c.high : null} max={max} /></td>
          {s.has_range && <td className="num pr-4 whitespace-nowrap">{c.low == null ? "–" : `${signed(c.low)} to ${signed(c.high)}`}</td>}
          <td className="num">{c.contribution == null ? "–" : `${signed(c.contribution, 2)}%`}</td></tr>)}</tbody>
      </table></div>
      {s.estimated_share < 0.9999 && <p className="mt-2 text-sm text-warn">⚠ Only {pct(s.estimated_share)} of the entered weight could be estimated. The rest is left out, not assumed to be safe.</p>}
    </Panel>
  );
}

function Params({ s, change, reset }: { s: Scenario; change: (param: string, value: number) => void; reset: () => void }) {
  // Local values keep the sliders responsive while the server recalculates.
  const [local, setLocal] = useState<Record<string, number>>(Object.fromEntries(s.params.map((p) => [p.id, p.value])));
  return (
    <div className="mb-4 rounded border border-line bg-raised/50 p-3">
      <div className="grid gap-4 sm:grid-cols-3">{s.params.map((p) => (
        <label key={p.id} className="text-sm"><span className="block">{p.label}</span>
          <span className="text-muted"><strong className="font-semibold text-ink">{fmt(local[p.id], p.max <= 5 ? 1 : 0)}</strong> {p.unit}</span>
          <input type="range" className="w-full accent-accent" min={p.min} max={p.max} step={p.max <= 5 ? 0.1 : 1} value={local[p.id]}
            onChange={(e) => { const v = Number(e.target.value); setLocal({ ...local, [p.id]: v }); change(p.id, v); }} /></label>))}</div>
      <button className="field mt-2 cursor-pointer" onClick={() => { setLocal(Object.fromEntries(s.params.map((p) => [p.id, p.default]))); reset(); }}>Restore defaults</button>
    </div>
  );
}

export default function Scenarios() {
  const { query } = useHoldings();
  const world = useGlobal();
  const [open, setOpen] = useState("usd");
  const [changes, setChanges] = useState<Record<string, number>>({});
  const extra = useDebounced(Object.entries(changes).map(([k, v]) => `${k}:${v}`).join(","), 200);
  const { data, error, retry } = useApi<ScenarioData>(query ? `/api/scenarios?holdings=${query}${extra && `&changes=${extra}`}` : null);
  const intro = (
    <div><h1 className="text-2xl font-semibold">Scenarios</h1>
      <p className="mt-1 max-w-prose text-sm text-muted">Illustrative sensitivities for hypothetical events. They are not forecasts, and no probability is attached to any of them.</p></div>);
  if (!query) return <>{intro}<p className="py-16 text-center">Scenarios need valid weights. <Link className="link" to="/portfolio">Enter a hypothetical portfolio</Link></p></>;
  if (error) return <Failure message={error} retry={retry} />;
  if (!data) return <Loading />;
  const chosen = data.scenarios.find((s) => s.id === open) ?? data.scenarios[0];
  const max = largest(data.scenarios);
  return (
    <div className="grid grid-cols-1 gap-4">
      {intro}
      <Panel title="Effect on the whole portfolio" note={<>Uses your weights ({fmt(data.total)}% of the portfolio). Any other holdings are left out. <Link className="link" to="/portfolio">Change weights</Link></>}>
        <div className="relative overflow-x-auto"><table className="w-full min-w-2xl text-sm">
          <thead><tr className="border-b border-line"><th className="py-2 pr-4">Scenario</th><th className="pr-4">Sensitivity</th><th className="num pr-4">Effect</th><th className="w-1/3 pr-4"><span className="sr-only">Chart</span></th><th className="num">Range</th></tr></thead>
          <tbody>{data.scenarios.map((s) => <tr key={s.id} className={`border-b border-line/60 ${s.id === chosen.id ? "bg-raised" : ""}`}>
            <td className="py-2 pr-4 pl-2"><button className="link cursor-pointer text-left" aria-pressed={s.id === chosen.id} onClick={() => setOpen(s.id)}>{s.name}</button></td>
            <td className="pr-4 text-muted">{BASIS[s.basis][0].replace(" sensitivity", "")}</td>
            <td className="num pr-4 font-semibold">{s.impact == null ? "–" : `${signed(s.impact, 1)}%`}</td>
            <td className="pr-4"><ImpactBar value={s.impact} low={s.has_range ? s.low : null} high={s.has_range ? s.high : null} max={max} /></td>
            <td className="num whitespace-nowrap">{s.has_range && s.low != null ? `${signed(s.low)} to ${signed(s.high)}` : "–"}</td></tr>)}</tbody>
        </table></div>
        <p className="mt-3 text-xs text-muted">Do not add these up: each scenario treats the holdings as a different kind of asset, and the events overlap. White line: range from the sensitivity alone, using the slope's 95% interval where it is measured and ±50% where it is assumed. Red is a loss, blue a gain.</p>
      </Panel>
      <Detail s={chosen} live={world.data?.series.find((g) => g.id === SCALE[chosen.id])} change={(p, v) => setChanges((c) => ({ ...c, [`${chosen.id}.${p}`]: v }))}
        reset={() => setChanges((c) => Object.fromEntries(Object.entries(c).filter(([k]) => !k.startsWith(`${chosen.id}.`))))} />
    </div>
  );
}
