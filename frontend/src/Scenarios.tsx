import { useState } from "react";
import { Link } from "react-router-dom";
import { type GlobalSeries, type Num, type Scenario, type ScenarioData, useApi } from "./api";
import { useGlobal } from "./Global";
import { BasisLine, FundSize, Modes, money, useDebounced, useHoldings, WORDS } from "./holdings";
import { day, Failure, fmt, Loading, Panel, pct, Scroll, signed, Warning } from "./ui";

const BASIS = {
  measured: ["Measured", "Estimated from historical data. The past relationship may not hold."],
  assumed: ["Assumed", "Chosen by judgement, not estimated from data. You can change it here."],
  mixed: ["Part measured", "The exposure is measured. Its effect on asset values is assumed."],
} as const;

/** How the number for one country is worked out, in words. */
const FORMULA: Record<string, string> = {
  dollar_beta: "Change in value = slope × rise in the dollar. The slope comes from up to 60 months of currency changes against the broad dollar index.",
  worst_fall: "Change in value = the currency's largest fall over 63 trading days since 2008 × the share you choose.",
  fuel_trade: "Change in value = net fuel exports (% of GDP) × change in fuel price × assumed effect per 1% of GDP.",
  share_beta: "Change in value = −fall × beta. The beta is how much each market's fund moved on average when the emerging market fund moved 1%, over 60 months.",
  spillover: "Change in value = −fall × slope. The slope is how much each market's fund moved on average when the falling market's fund moved 1%, over 60 months. It includes everything else that moved both.",
  replay: "Change in value = the return of each market's fund between the two dates × the share you choose.",
  tilted: "Change in value = −shock × assumed sensitivity × tilt. A factor score of 50 takes the average loss, and a higher score takes more.",
};

function ImpactBar({ value, low, high, max }: { value: Num; low?: Num; high?: Num; max: number }) {
  if (value == null) return <span className="text-note text-muted">Not estimated</span>;
  const at = (v: number) => 50 + (v / max) * 50;
  return (
    <div className="relative h-5 min-w-24 sm:min-w-36" aria-hidden>
      <div className="absolute inset-y-0 left-1/2 w-px bg-axis" />
      <div className={`absolute inset-y-1 ${value < 0 ? "rounded-l bg-up" : "rounded-r bg-down"}`}
        style={value < 0 ? { left: `${at(value)}%`, right: "50%" } : { left: "50%", width: `${at(value) - 50}%` }} />
      {low != null && high != null && <div className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-ink" style={{ left: `${at(low)}%`, width: `${at(high) - at(low)}%` }} />}
    </div>
  );
}

const largest = (rows: { impact: Num; low: Num; high: Num }[]) =>
  Math.max(0.01, ...rows.flatMap((r) => [r.impact, r.low, r.high]).map((v) => Math.abs(v ?? 0)));

/** Which live FRED series puts a scenario's shock in scale. */
const SCALE: Record<string, string> = { rates: "DGS10", fuel: "DCOILBRENTEU" };

function Params({ s, change, reset }: { s: Scenario; change: (param: string, value: number) => void; reset: () => void }) {
  // Local values keep the sliders responsive while the server recalculates.
  const [local, setLocal] = useState<Record<string, number>>(Object.fromEntries(s.params.map((p) => [p.id, p.value])));
  const changed = s.params.some((p) => local[p.id] !== p.default);
  return (
    <div className="mb-6 rounded-md bg-raised/60 p-4">
      <div className="grid gap-x-8 gap-y-4 sm:grid-cols-3">{s.params.map((p) => (
        <label key={p.id} className="text-sm"><span className="flex justify-between gap-3"><span>{p.label}</span>
          <strong className="font-semibold whitespace-nowrap">{fmt(local[p.id], p.max <= 5 ? 1 : 0)}{p.unit === "%" && "%"}</strong></span>
          <input type="range" className="mt-1 w-full accent-accent" min={p.min} max={p.max} step={p.max <= 5 ? 0.1 : 1} value={local[p.id]}
            onChange={(e) => { const v = Number(e.target.value); setLocal({ ...local, [p.id]: v }); change(p.id, v); }} />
          {p.unit !== "%" && <span className="block text-note text-muted">{p.unit[0].toUpperCase() + p.unit.slice(1)}</span>}</label>))}</div>
      {changed && <button type="button" className="field mt-3" onClick={() => { setLocal(Object.fromEntries(s.params.map((p) => [p.id, p.default]))); reset(); }}>Restore defaults</button>}
    </div>
  );
}

function Detail({ s, of, live, change, reset }: { s: Scenario; of: string; live?: GlobalSeries; change: (param: string, value: number) => void; reset: () => void }) {
  const max = largest(s.countries);
  const [basis, meaning] = BASIS[s.basis];
  const isDate = s.countries.some((c) => c.driver_date), isMonths = s.countries.some((c) => c.months);   // only a slope counts its months
  return (
    <Panel title={s.name} note={s.question} id="detail">
      <Params key={s.id} s={s} change={change} reset={reset} />
      {s.note && <div className="mb-5 max-w-[80ch]"><Warning>{s.note}</Warning></div>}
      {live?.largest_rise && <p className="mb-5 max-w-[80ch] text-sm text-muted">For scale: the largest 12-month rise in the {live.name} since {live.since.slice(0, 4)} was <strong className="font-semibold text-ink">{fmt(live.largest_rise.value, 1)}{live.kind === "percent" ? "%" : " percentage points"}</strong>, in the year to {day(live.largest_rise.date)}. Fetched live from <a className="link" href={live.url} target="_blank" rel="noreferrer">FRED®</a>. It does not change the result.</p>}
      <Scroll label="Effect by country"><table className="w-full text-sm sm:min-w-2xl">
        <thead><tr className="border-b border-line text-note"><th className="pr-4">Market</th><th className="num pr-6 max-sm:hidden">{s.driver}</th>
          <th className="w-2/5 pr-4 text-center"><span className="max-sm:sr-only">Change in value of the holding</span></th><th className="num pr-4">Change</th>{s.has_range && <th className="num pr-4 max-sm:hidden">Range</th>}<th className="num">{of}</th></tr></thead>
        <tbody>{s.countries.map((c) => <tr key={c.iso3} className="border-b border-line/60 last:border-0">
          <th scope="row" className="py-2 pr-4 font-medium text-ink">{c.name}</th>
          <td className="num py-1 pr-6 max-sm:hidden">{fmt(c.driver, isMonths ? 2 : 1)}{isDate && c.driver_date && <span className="block text-xs text-muted">{day(c.driver_date)}</span>}{isMonths && c.months && <span className="block text-xs text-muted">{c.months} months</span>}</td>
          <td className="pr-4"><ImpactBar value={c.impact} low={s.has_range ? c.low : null} high={s.has_range ? c.high : null} max={max} /></td>
          <td className="num pr-4">{c.impact == null ? "–" : `${signed(c.impact)}%`}</td>
          {s.has_range && <td className="num pr-4 whitespace-nowrap text-muted max-sm:hidden">{c.low == null ? "–" : `${signed(c.low)} to ${signed(c.high)}`}</td>}
          <td className="num">{c.contribution == null ? "–" : `${signed(c.contribution, 2)}%`}</td></tr>)}</tbody>
      </table></Scroll>
      {s.estimated_share < 0.9999 && <div className="mt-3"><Warning>Only {pct(s.estimated_share)} of the holdings could be estimated. The rest is left out, not assumed to be safe.</Warning></div>}
      <dl className="mt-6 grid gap-x-10 gap-y-4 border-t border-line pt-5 text-sm sm:grid-cols-3">
        <div><dt className="font-medium">Holdings are treated as</dt><dd className="mt-0.5 text-muted">{s.treats}.</dd></div>
        <div><dt className="font-medium">How it is worked out</dt><dd className="mt-0.5 text-muted">{FORMULA[s.kind]}</dd></div>
        <div><dt className="font-medium">{basis} sensitivity</dt><dd className="mt-0.5 text-muted">{meaning}</dd></div>
      </dl>
    </Panel>
  );
}

export default function Scenarios() {
  const { mode, request, example } = useHoldings();
  const world = useGlobal();
  const [open, setOpen] = useState<string | null>(null);
  const [changes, setChanges] = useState<Record<string, number>>({});
  const payload = request({ changes: Object.entries(changes).map(([k, v]) => `${k}:${v}`).join(",") });
  const body = useDebounced(payload, 200);
  const { data: found, error, retry, loading } = useApi<ScenarioData>(body && "/api/scenarios", body);
  // Results of the mode chosen before must not show under the new one's name.
  const data = found?.mode === mode ? found : undefined;
  const updating = loading || body !== payload;
  const max = data ? largest(data.scenarios) : 1, most = Math.max(0, ...data?.scenarios.map((s) => s.estimated_share) ?? []);
  const chosen = data?.scenarios.find((s) => s.id === (open ?? (mode === "own" ? "fx" : "equity"))) ?? data?.scenarios[0];
  return (
    <div className="grid grid-cols-1 gap-7 print:gap-4">
      <div><h1 className="page-title">Scenarios</h1>
        <p className="lead mt-2">{body && data ? data.text : "Stress tests that show what a shock could do to a fund."}</p></div>
      <div className="grid gap-3"><Modes />
        {data && <BasisLine basis={data.basis}>{mode !== "calpers" && <FundSize standard={data.fund_bn} />}</BasisLine>}</div>
      {error ? <Failure message={error} retry={retry} /> : !body ? <p className="py-12 text-center text-muted">The tests need a mix of holdings. <Link className="link" to="/portfolio">Enter one on the portfolio page</Link></p>
        : !data || !chosen ? <Loading /> : <>
        <Panel title="Stress tests" className="print:break-inside-auto"
          note={mode === "own" ? <>{example ? "Example: 1% of the fund in each market." : `On your mix, ${fmt(data.total, 2)}% of the fund.`} <Link className="link" to="/portfolio">Change the mix</Link></>
            : <>{most < 0.9999 && `Every test covers ${pct(most)} of the holdings or less, because this dashboard does not follow the other markets. `}{data.skipped.length > 0 && `Left out, because they are tests for bonds: ${data.skipped.join(" and ")}.`}</>}>
          <Scroll label="Effect by scenario"><table className="w-full text-sm sm:min-w-3xl">
            <thead><tr className="border-b border-line text-note max-sm:hidden"><th className="pl-3">What happens</th><th className="w-1/3 px-4 text-center">Effect on {data.whole}</th>
              <th className="num pr-4">Percent</th><th className="num pr-4">Dollars</th><th className="num pr-3">Range, %</th></tr></thead>
            <tbody>{data.scenarios.map((s) => <tr key={s.id} className={`relative border-b border-line/60 last:border-0 hover:bg-raised/60 ${s.id === chosen.id ? "bg-raised" : ""}`}>
              <td className="py-3 pl-3"><button type="button" className="cursor-pointer text-left font-medium after:absolute after:inset-0 hover:text-accent" aria-pressed={s.id === chosen.id} onClick={() => setOpen(s.id)}>{s.name}</button>
                <span className="block max-w-[46ch] text-note text-muted">{s.question}</span>
                {/* On a phone the result sits under the question instead of in columns off the screen. */}
                <span className="mt-1.5 block pr-3 sm:hidden"><ImpactBar value={s.impact} low={s.has_range ? s.low : null} high={s.has_range ? s.high : null} max={max} />
                  <span className="flex justify-between tabular-nums"><strong className="font-semibold">{s.impact == null ? "–" : `${signed(s.impact, 2)}%`}</strong>{money(s.usd_m)}</span></span>
                {s.estimated_share < most - 0.0001 && <span className="block text-note text-warn">Covers {pct(s.estimated_share)} of the holdings</span>}</td>
              <td className="px-4 max-sm:hidden"><ImpactBar value={s.impact} low={s.has_range ? s.low : null} high={s.has_range ? s.high : null} max={max} /></td>
              <td className="num pr-4 font-semibold max-sm:hidden">{s.impact == null ? "–" : `${signed(s.impact, 2)}%`}</td>
              <td className="num pr-4 whitespace-nowrap max-sm:hidden">{money(s.usd_m)}</td>
              <td className="num pr-3 whitespace-nowrap text-muted max-sm:hidden">{s.has_range && s.low != null ? `${signed(s.low, 2)} to ${signed(s.high, 2)}` : "–"}</td></tr>)}</tbody>
          </table></Scroll>
          <p className="mt-3 max-w-[110ch] text-note text-muted">{updating ? <span role="status">Recalculating…</span>
            : <><span className="print:hidden">Select a test to see each market and change the size of the shock. </span>Orange is a loss, blue a gain. The thin line is the range from uncertain sensitivities: a 95% interval where they are measured, ±50% where they are assumed. No test is a forecast or has a probability.</>}</p>
        </Panel>
        <Detail s={chosen} of={WORDS[mode].of} live={world.data?.series.find((g) => g.id === SCALE[chosen.id])} change={(p, v) => setChanges((c) => ({ ...c, [`${chosen.id}.${p}`]: v }))}
          reset={() => setChanges((c) => Object.fromEntries(Object.entries(c).filter(([k]) => !k.startsWith(`${chosen.id}.`))))} />
      </>}
    </div>
  );
}
