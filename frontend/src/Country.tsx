import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { type CountryDetail, type IndicatorRow, type Series, useApi } from "./api";
import Briefing from "./Briefing";
import LineChart, { type Row } from "./LineChart";
import { Band, day, decimals, Failure, fmt, Headlines, Loading, Movers, Panel, pct, RangeBar, Scroll, signed, StatusTag } from "./ui";

function Stat({ label, children, note }: { label: string; children: React.ReactNode; note?: React.ReactNode }) {
  return <div><p className="text-sm text-muted">{label}</p><p className="text-2xl font-semibold">{children}</p>{note && <p className="text-xs text-muted">{note}</p>}</div>;
}

function Indicator({ i }: { i: IndicatorRow }) {
  return (
    <tr className="border-t border-line/60 align-top">
      <td className="py-2 pr-4"><details><summary className="cursor-pointer">{i.name}</summary>
        <p className="mt-1 max-w-prose text-xs text-muted">{i.why} {i.direction}. Scoring curve: {i.points.map(([v, s]) => `${v} → ${s}`).join(", ")}.
          {i.published_at && ` Source updated ${day(i.published_at)}.`}{i.retrieved_at && ` Retrieved ${day(i.retrieved_at)}.`}</p></details></td>
      <td className="num py-2 pr-1 whitespace-nowrap">{fmt(i.value, decimals(i.unit))}</td>
      <td className="py-2 pr-4 text-xs text-muted">{i.value == null ? "" : i.unit}</td>
      <td className="num py-2 pr-4">{fmt(i.score, 0)}</td>
      <td className="num py-2 pr-4">{i.effective_weight ? fmt(i.contribution) : "–"}</td>
      <td className="py-2 pr-4 whitespace-nowrap">{day(i.obs_date)}</td>
      <td className="py-2 pr-4"><StatusTag status={i.status} /></td>
      <td className="py-2 text-xs">{i.source_url ? <a className="link" href={i.source_url} target="_blank" rel="noreferrer">{i.source}: {i.source_series}</a> : i.source ?? "–"}</td>
    </tr>
  );
}

function IndicatorHistory({ iso3, detail }: { iso3: string; detail: CountryDetail }) {
  const options = detail.categories.flatMap((c) => c.indicators).filter((i) => i.status !== "not_connected" && i.status !== "missing");
  const [id, setId] = useState("gov_debt");
  const chosen = options.some((o) => o.id === id) ? id : options[0]?.id;
  const { data, error } = useApi<Series>(chosen ? `/api/series/${chosen}?countries=${iso3}` : null);
  const points = data?.series[iso3] ?? [];
  const rows: Row[] = points.map((p, k) => ({
    date: p.date, value: p.projection ? null : p.value,
    // The projection line starts from the last actual value, so the two join up.
    projection: p.projection || points[k + 1]?.projection ? p.value : null,
  }));
  const projected = points.some((p) => p.projection);
  return (
    <Panel title="Indicator history" note={projected ? "Dashed: source projections. Shown for context, never scored." : undefined}
      action={<label className="text-sm text-muted">Indicator <select className="field ml-1 max-w-56" value={chosen} onChange={(e) => setId(e.target.value)}>
        {options.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></label>}>
      {error ? <p className="text-sm text-muted">{error}</p> : !data ? <Loading /> : <>
        <p className="mb-1 text-sm text-muted">{data.name}, {data.unit}</p>
        <LineChart rows={rows} label={`${data.name} history`} digits={decimals(data.unit)} lines={[
          { key: "value", name: "Actual or estimate", color: "var(--color-series-1)" },
          ...(projected ? [{ key: "projection", name: "Projection", color: "var(--color-muted)", dashed: true }] : [])]} />
      </>}
    </Panel>
  );
}

export default function Country() {
  const iso3 = useParams().iso3 ?? "";
  const { data, error, retry } = useApi<CountryDetail>(`/api/countries/${encodeURIComponent(iso3)}`);
  const [line, setLine] = useState("score");
  if (error) return <Failure message={error} retry={retry} />;
  if (!data) return <Loading />;
  const s = data.summary;
  const lineName = data.categories.find((c) => c.id === line)?.name ?? "Overall score";
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <div className="xl:col-span-2">
        <p className="text-sm text-muted"><Link className="link" to="/">Overview</Link> / {s.region}</p>
        <div className="flex flex-wrap items-center justify-between gap-3"><h1 className="mt-1 text-2xl font-semibold">{s.name}</h1>
          <Link className="field hover:border-accent" to={`/country/${iso3}/report`}>Open research report</Link></div>
      </div>
      <section aria-label="Summary" className="grid grid-cols-2 gap-5 rounded-lg border border-line bg-panel p-5 lg:grid-cols-5 xl:col-span-2">
        <Stat label="Risk score (0–100)" note={<Band band={s.band} />}>{fmt(s.score)}</Stat>
        <Stat label="Rank (1 = highest risk)" note={s.rank_range[0] != null && `${s.rank_range[0]} to ${s.rank_range[1]} when weights vary`}>{s.rank ?? "–"}</Stat>
        <Stat label="12-month change" note={s.coverage_changed ? "Data availability also changed" : `From ${fmt(s.score_year_ago)}`}>{signed(s.change_12m)}</Stat>
        <Stat label="Coverage" note="Share of model weight with data">{pct(s.coverage)}</Stat>
        <div className="col-span-2 lg:col-span-1"><p className="mb-2 text-sm text-muted">Uncertainty</p><RangeBar s={s} />
          <p className="mt-1 text-xs text-muted">Missing data alone allows {fmt(s.bounds[0], 0)} to {fmt(s.bounds[1], 0)}</p></div>
      </section>

      <Panel title="Risk by category" note="Bar: today. Vertical mark: 12 months ago.">
        <ul className="space-y-3">{data.categories.map((c) => (
          <li key={c.id} className="text-sm">
            <div className="flex justify-between gap-3"><span>{c.name} <span className="text-muted">· {pct(c.weight)} weight</span></span>
              <span className="num">{c.score == null ? <span className="text-warn">⚠ Not enough data</span> : fmt(c.score)}</span></div>
            <div className="relative mt-1 h-2.5 rounded-r bg-raised" aria-hidden>
              {c.score != null && <div className="h-full rounded-r bg-series-1" style={{ width: `${c.score}%` }} />}
              {c.score_year_ago != null && <div className="absolute -inset-y-0.5 w-0.5 bg-ink" style={{ left: `${c.score_year_ago}%` }} />}
            </div>
          </li>))}</ul>
      </Panel>
      <Panel title="What moved the score in 12 months" note="Largest seven. All indicators together add up to the total change. Red raised the score, blue lowered it.">
        <Movers rows={data.movers.slice(0, 7)} />
      </Panel>

      <div className="min-w-0 xl:col-span-2"><Briefing iso3={iso3} /></div>

      <Panel title="Score history" note="Uses today's revised data, not what was known at the time."
        action={<label className="text-sm text-muted">Show <select className="field ml-1" value={line} onChange={(e) => setLine(e.target.value)}>
          <option value="score">Overall score</option>{data.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>}>
        <LineChart rows={data.history as Row[]} domain={[0, 100]} label={`${lineName} history for ${s.name}`}
          lines={[{ key: line, name: lineName, color: "var(--color-series-1)" }]} />
      </Panel>
      <Panel title={`${data.currency} against the US dollar`} note={`US dollar value of one ${data.currency}, five years ago = 100. Falling means depreciation.${data.fx_note ? ` ${data.fx_note}` : ""}`}>
        <LineChart rows={data.fx} label={`US dollar value of ${data.currency}`} lines={[{ key: "value", name: data.currency, color: "var(--color-series-1)" }]} />
      </Panel>

      <Panel title="Every indicator behind the score" className="xl:col-span-2" note="Contributions add up to the overall score. Open an indicator to see why it is included and how it is scored.">
        <Scroll label="Indicators"><table className="w-full min-w-4xl text-sm">
          <thead><tr><th className="py-2 pr-4">Indicator</th><th className="num pr-1">Value</th><th>Unit</th><th className="num pr-4">Score</th>
            <th className="num pr-4">Contribution</th><th className="pr-4">Date</th><th className="pr-4">Status</th><th>Source</th></tr></thead>
          {data.categories.map((c) => <tbody key={c.id}>
            <tr className="border-t border-line bg-raised/60"><th colSpan={8} scope="rowgroup" className="px-2 py-1.5 text-ink">{c.name}</th></tr>
            {c.indicators.map((i) => <Indicator key={i.id} i={i} />)}</tbody>)}
        </table></Scroll>
      </Panel>
      <IndicatorHistory iso3={iso3} detail={data} />
      <Panel title="Recent headlines">
        <Headlines rows={data.news} />
        <p className="mt-4 text-sm text-muted">Not covered: equity market performance, because no free source with suitable terms is connected, and credit ratings, which are licensed data.</p>
      </Panel>
    </div>
  );
}
