import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { type Comparison, type Methodology, type Overview, type Series, type Summary, useApi } from "./api";
import LineChart, { type Row } from "./LineChart";
import { Band, day, decimals, Failure, fmt, Loading, Panel, pct, Scroll, signed, StatusTag } from "./ui";

const color = (slot: number) => `var(--color-series-${slot + 1})`;

/** Merge per-country series into rows by date. */
function merge(series: Record<string, { date: string; value: number | null }[]>): Row[] {
  const rows = new Map<string, Row>();
  for (const [key, points] of Object.entries(series))
    for (const p of points) rows.set(p.date, { ...(rows.get(p.date) ?? { date: p.date }), [key]: p.value });
  return [...rows.values()].sort((a, b) => a.date.localeCompare(b.date));
}

export default function Compare() {
  const [params, setParams] = useSearchParams();
  // Each country keeps its slot, and so its colour, until it is removed. "-" marks an empty slot.
  const slots = (params.get("c") ?? "BRA,MEX,TUR").split(",").slice(0, 4);
  const chosen = slots.filter((c) => c && c !== "-");
  const all = useApi<Overview>("/api/overview");
  const model = useApi<Methodology>("/api/methodology");
  const { data, error, retry } = useApi<Comparison>(chosen.length > 1 ? `/api/compare?countries=${chosen.join(",")}` : null);
  const [indicator, setIndicator] = useState("inflation");
  const hist = useApi<Series>(chosen.length ? `/api/series/${indicator}?countries=${chosen.join(",")}` : null);

  if (all.error) return <Failure message={all.error} retry={all.retry} />;
  if (!all.data) return <Loading />;
  const toggle = (iso3: string) => {
    const next = [...slots];
    const at = next.indexOf(iso3);
    if (at >= 0) next[at] = "-";
    else { const free = next.findIndex((c) => !c || c === "-"); free >= 0 ? next.splice(free, 1, iso3) : next.push(iso3); }
    setParams({ c: next.join(",") }, { replace: true });
  };
  const names = new Map(all.data.countries.map((c) => [c.iso3, c.name]));
  const lines = chosen.map((c) => ({ key: c, name: names.get(c) ?? c, color: color(slots.indexOf(c)) }));
  // While a new selection loads, show only countries the current answer contains.
  const shown = data ? data.countries.filter((c) => chosen.includes(c.iso3)) : [];
  const dot = (iso3: string) => <span aria-hidden className="mr-1.5 inline-block size-2.5 rounded-full" style={{ background: color(slots.indexOf(iso3)) }} />;
  const heads = shown.map((c) => <th key={c.iso3} className="num py-2 pr-4 whitespace-nowrap">{dot(c.iso3)}{c.name}</th>);

  const summary: [string, (c: Summary) => React.ReactNode][] = [
    ["Overall score", (c) => <strong className="font-semibold">{fmt(c.score)}</strong>],
    ["Band", (c) => <Band band={c.band} />],
    ["Range when weights vary", (c) => `${fmt(c.weight_range[0])} to ${fmt(c.weight_range[1])}`],
    ["12-month change", (c) => signed(c.change_12m)],
    ["Coverage", (c) => pct(c.coverage)],
  ];
  for (const k of model.data?.categories ?? []) summary.push([k.name, (c) => fmt(c.categories[k.id])]);

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <div className="xl:col-span-2">
        <h1 className="text-2xl font-semibold">Compare countries</h1>
        <fieldset className="mt-3 flex flex-wrap gap-2"><legend className="mb-2 text-sm text-muted">Choose two to four</legend>
          {[...all.data.countries].sort((a, b) => a.name.localeCompare(b.name)).map((c) => {
            const on = chosen.includes(c.iso3);
            return <label key={c.iso3} className={`field flex items-center gap-2 ${on ? "border-accent" : ""} ${!on && chosen.length >= 4 ? "opacity-50" : "cursor-pointer"}`}>
              <input type="checkbox" checked={on} disabled={!on && chosen.length >= 4} onChange={() => toggle(c.iso3)} className="accent-accent" />{c.name}</label>;
          })}</fieldset>
      </div>
      {chosen.length < 2 ? <p className="py-10 text-center text-muted xl:col-span-2">Choose at least two countries.</p>
        : error ? <div className="xl:col-span-2"><Failure message={error} retry={retry} /></div>
        : !data ? <Loading /> : <>
        <Panel title="Scores" className="xl:col-span-2">
          <Scroll label="Category scores"><table className="w-full text-sm">
            <thead><tr className="border-b border-line"><th className="py-2 pr-4">Item</th>{heads}</tr></thead>
            <tbody>
              {summary.map(([name, cell]) => (
                <tr key={name} className="border-b border-line/60"><td className="py-2 pr-4 text-muted">{name}</td>
                  {shown.map((c) => <td key={c.iso3} className="num py-2 pr-4">{cell(c)}</td>)}</tr>))}
            </tbody></table></Scroll>
        </Panel>
        <Panel title="Score history" note="Uses today's revised data, not what was known at the time.">
          <LineChart domain={[0, 100]} label="Risk score history by country" lines={lines.filter((l) => data.history[l.key])}
            rows={merge(Object.fromEntries(shown.map((c) => [c.iso3, data.history[c.iso3].map((h) => ({ date: h.date, value: h.score }))])))} />
        </Panel>
        <Panel title="Indicator history" action={<label className="text-sm text-muted">Indicator <select className="field ml-1 max-w-56" value={indicator} onChange={(e) => setIndicator(e.target.value)}>
          {(model.data?.categories ?? []).flatMap((c) => c.indicators).filter((i) => i.connected).map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select></label>}>
          {hist.error ? <p className="text-sm text-muted">{hist.error}</p> : !hist.data ? <Loading /> : <>
            <p className="mb-1 text-sm text-muted">{hist.data.name}, {hist.data.unit}. Projections excluded.</p>
            <LineChart label={`${hist.data.name} by country`} digits={decimals(hist.data.unit)} lines={lines.filter((l) => hist.data!.series[l.key])}
              rows={merge(Object.fromEntries(Object.entries(hist.data.series).map(([k, v]) => [k, v.filter((p) => !p.projection)])))} /></>}
        </Panel>
        <Panel title="Indicators side by side" className="xl:col-span-2" note="Each cell shows the value, then its 0–100 risk score. Dates can differ between countries.">
          <Scroll label="Indicators"><table className="w-full text-sm">
            <thead><tr className="border-b border-line"><th className="py-2 pr-4">Indicator</th>{heads}</tr></thead>
            <tbody>{data.table.map((r) => <tr key={r.id} className="border-b border-line/60 align-top">
              <td className="py-2 pr-4">{r.name}<span className="block text-xs text-muted">{r.unit}</span></td>
              {shown.map((c) => { const x = r.cells[c.iso3]; return <td key={c.iso3} className="num py-2 pr-4">
                {x.value == null ? <StatusTag status={x.status} /> : <>{fmt(x.value, decimals(r.unit))} <span className="text-muted">/ {fmt(x.score, 0)}</span>
                  <span className="block text-xs text-muted">{day(x.obs_date)}</span></>}</td>; })}</tr>)}</tbody></table></Scroll>
        </Panel>
        <Panel title="Currency correlation" className="xl:col-span-2"
          note={`Monthly changes against the US dollar over the last ${data.correlation.months} months. Pairs need ${data.correlation.minimum} shared months. High values mean the currencies tend to fall together, which weakens diversification.`}>
          <Scroll label="Currency correlation"><table className="text-sm">
            <thead><tr><th className="py-2 pr-4">Currency of</th>{heads}</tr></thead>
            <tbody>{shown.map((a) => <tr key={a.iso3} className="border-t border-line/60"><td className="py-2 pr-6">{dot(a.iso3)}{a.name}</td>
              {shown.map((b) => { const p = data.correlation.pairs.find((x) => x.a === a.iso3 && x.b === b.iso3);
                return <td key={b.iso3} className="num py-2 pr-4" title={p ? `${p.n} months` : undefined}>{p?.value == null ? <span className="text-xs text-muted">Not enough data</span> : fmt(p.value, 2)}</td>; })}</tr>)}</tbody></table></Scroll>
          <p className="mt-2 text-xs text-muted">All pairs share the US dollar side, so some correlation reflects the dollar itself.</p>
        </Panel>
      </>}
      <p className="text-sm text-muted xl:col-span-2">Need the detail behind one number? Open {chosen.map((c, k) => <span key={c}>{k > 0 && ", "}<Link className="link" to={`/country/${c}`}>{names.get(c) ?? c}</Link></span>)}.</p>
    </div>
  );
}
