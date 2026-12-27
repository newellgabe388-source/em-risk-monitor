import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { type Comparison, type Methodology, type Overview, type Series, type Summary, useApi } from "./api";
import LineChart, { type Row } from "./LineChart";
import { Chips, Dot, usePicks } from "./picks";
import { Band, Change, day, decimals, Failure, fmt, Loading, minus, Panel, pct, Score, Scroll, StatusTag } from "./ui";

/** Merge per-country series into rows by date. */
function merge(series: Record<string, { date: string; value: number | null }[]>): Row[] {
  const rows = new Map<string, Row>();
  for (const [key, points] of Object.entries(series))
    for (const p of points) rows.set(p.date, { ...(rows.get(p.date) ?? { date: p.date }), [key]: p.value });
  return [...rows.values()].sort((a, b) => a.date.localeCompare(b.date));
}

export default function Compare() {
  const picks = usePicks("BRA,MEX,TUR"), { chosen } = picks;
  const all = useApi<Overview>("/api/overview");
  const model = useApi<Methodology>("/api/methodology");
  const { data, error, retry } = useApi<Comparison>(chosen.length > 1 ? `/api/compare?countries=${chosen.join(",")}` : null);
  const [indicator, setIndicator] = useState("inflation");
  const hist = useApi<Series>(chosen.length ? `/api/series/${indicator}?countries=${chosen.join(",")}` : null);

  if (all.error) return <Failure message={all.error} retry={all.retry} />;
  if (!all.data) return <Loading />;
  const names = new Map(all.data.countries.map((c) => [c.iso3, c.name]));
  const lines = chosen.map((c) => ({ key: c, name: names.get(c) ?? c, color: picks.color(c) }));
  // While a new selection loads, show only countries the current answer contains.
  const shown = data ? data.countries.filter((c) => chosen.includes(c.iso3)) : [];
  const heads = shown.map((c) => <th key={c.iso3} scope="col" className="px-2 text-center whitespace-nowrap text-ink sm:px-3">
    <Link className="inline-flex items-center gap-1.5 font-semibold hover:text-accent hover:underline" to={`/country/${c.iso3}`}><Dot picks={picks} iso3={c.iso3} />{c.name}</Link></th>);
  const summary: [string, string | null, (c: Summary) => ReactNode][] = [
    ["Risk score", null, (c) => <Score value={c.score} digits={1} className="text-base font-semibold!" />],
    ["Risk band", null, (c) => <Band band={c.band} />],
    [`${all.data.classification.short} class`, "It decides which markets are ranked, not the score", (c) => c.class_name],
    ["12-month change", null, (c) => <Change value={c.change_12m} />],
    ...(model.data?.categories ?? []).map((k): [string, string, (c: Summary) => ReactNode] => [k.name, k.covers, (c) => <Score value={c.categories[k.id]} />]),
    ["Range with other weights", "90% of results when the factor weights vary", (c) => (c.weight_range[0] == null ? "–" : `${fmt(c.weight_range[0], 0)} to ${fmt(c.weight_range[1], 0)}`)],
    ["Data available", "Share of the score backed by data", (c) => pct(c.coverage)],
  ];

  return (
    <div className="grid grid-cols-1 gap-7 lg:grid-cols-2">
      <div className="lg:col-span-2">
        <h1 className="page-title">Compare markets</h1>
        <p className="lead mt-2">See two to four markets side by side: their scores, history, indicators and how closely their currencies move together.</p>
        <Chips picks={picks} markets={all.data.countries} legend="Choose two to four markets" className="mt-5" />
      </div>
      {chosen.length < 2 ? <p className="py-10 text-center text-muted lg:col-span-2">Choose at least two markets.</p>
        : error ? <div className="lg:col-span-2"><Failure message={error} retry={retry} /></div>
        : !data ? <div className="lg:col-span-2"><Loading /></div> : <>
        <Panel title="Scores side by side" className="lg:col-span-2">
          <Scroll label="Category scores"><table className="w-full text-sm">
            <thead><tr className="border-b border-line"><th className="pin">Measure</th>{heads}</tr></thead>
            <tbody>
              {summary.map(([name, note, cell]) => (
                <tr key={name} className="border-b border-line/60 last:border-0"><th scope="row" className="pin py-2 pr-3 font-medium text-ink sm:min-w-40">{name}{note && <span className="block text-note font-normal text-muted max-sm:hidden">{note}</span>}</th>
                  {shown.map((c) => <td key={c.iso3} className="px-2 py-2 text-center tabular-nums sm:px-3">{cell(c)}</td>)}</tr>))}
            </tbody></table></Scroll>
        </Panel>
        <Panel title="Score history" note="Uses today's revised data, not what was known at the time.">
          <LineChart scores label="Risk score history by market" lines={lines.filter((l) => data.history[l.key])}
            rows={merge(Object.fromEntries(shown.map((c) => [c.iso3, data.history[c.iso3].map((h) => ({ date: h.date, value: h.score }))])))} />
        </Panel>
        <Panel title="One indicator over time" note={hist.data && `${hist.data.name}, ${minus(hist.data.unit)}. Projections are left out.`}
          action={<label className="text-sm text-muted">Indicator <select className="field ml-1 max-w-56" value={indicator} onChange={(e) => setIndicator(e.target.value)}>
            {(model.data?.categories ?? []).map((c) => ({ ...c, indicators: c.indicators.filter((i) => i.connected) })).filter((c) => c.indicators.length).map((c) =>
              <optgroup key={c.id} label={c.name}>{c.indicators.map((i) => <option key={i.id} value={i.id}>{i.short}</option>)}</optgroup>)}</select></label>}>
          {hist.error ? <p className="text-sm text-muted">{hist.error}</p> : !hist.data ? <Loading /> :
            <LineChart label={`${hist.data.name} by market`} digits={decimals(hist.data.unit)} lines={lines.filter((l) => hist.data!.series[l.key])}
              rows={merge(Object.fromEntries(Object.entries(hist.data.series).map(([k, v]) => [k, v.filter((p) => !p.projection)])))} />}
        </Panel>
        <Panel title="Indicators side by side" className="lg:col-span-2" note="The latest value with its 0 to 100 risk score. Dates can differ between markets.">
          <Scroll label="Indicators"><table className="w-full text-sm">
            <thead><tr className="border-b border-line"><th className="pin">Indicator</th>{heads}</tr></thead>
            <tbody>{data.table.map((r) => <tr key={r.id} className="border-b border-line/60 last:border-0">
              <th scope="row" title={r.name} className="pin py-2 pr-3 font-medium text-ink sm:min-w-40">{r.short}<span className="block text-note font-normal text-muted">{minus(r.unit)}</span></th>
              {shown.map((c) => { const x = r.cells[c.iso3]; return <td key={c.iso3} className="px-2 py-2 text-center tabular-nums sm:px-3">
                {x.value == null ? <StatusTag status={x.status} /> : <><span className="inline-flex items-center gap-2">{fmt(x.value, decimals(r.unit))}<Score value={x.score} className="min-w-9! px-1.5! text-note" /></span>
                  <span className="block text-xs text-muted">{day(x.obs_date)}</span></>}</td>; })}</tr>)}</tbody></table></Scroll>
        </Panel>
        <Panel title="Do their currencies move together?" className="lg:col-span-2"
          note={`Correlation of monthly changes against the dollar over the last ${data.correlation.months} months. Near 1 means the currencies tend to fall together, so holding both spreads less risk.`}>
          <Scroll label="Currency correlation"><table className="w-full max-w-3xl text-sm">
            <thead><tr className="border-b border-line"><th className="pin">Currency of</th>{heads}</tr></thead>
            <tbody>{shown.map((a) => <tr key={a.iso3} className="border-b border-line/60 last:border-0"><th scope="row" className="pin py-2.5 pr-4 font-medium text-ink">{a.name}</th>
              {shown.map((b) => { const p = data.correlation.pairs.find((x) => x.a === a.iso3 && x.b === b.iso3);
                return <td key={b.iso3} className="px-3 text-center tabular-nums" title={p ? `${p.n} months` : undefined}>{a.iso3 === b.iso3 ? <span className="text-muted">–</span> : p?.value == null ? <span className="text-note text-muted">Not enough data</span> : fmt(p.value, 2)}</td>; })}</tr>)}</tbody></table></Scroll>
          <p className="mt-3 text-note text-muted">A pair needs {data.correlation.minimum} shared months. Every pair has the dollar on one side, so part of the correlation reflects the dollar itself.</p>
        </Panel>
      </>}
    </div>
  );
}
