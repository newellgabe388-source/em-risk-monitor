import { FileText } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { type CategoryRow, type ClassRow, type CountryDetail, type EquityAnswer, type IndicatorRow, type Market, type Series, useApi } from "./api";
import Briefing from "./Briefing";
import FactorBreakdown, { factorWeight } from "./FactorBreakdown";
import LineChart, { type Row } from "./LineChart";
import { Band, Bands, Change, day, decimals, Failure, fmt, HeadlineLink, Loading, lower, measure, minus, month, Movers, NewsNote, Notice, Panel, pct, RangeBar, Scale, Score, ScoreGuide, Scroll, Segments, signed, Stat, StatusTag, useLevel } from "./ui";

const SHOWN = 5;

function FactorHistory({ rows }: { rows: CategoryRow[] }) {
  const level = useLevel();
  return <ul className="space-y-4.5">{[...rows].sort((a, b) => (b.score ?? -1) - (a.score ?? -1)).map((c) => (
    <li key={c.id} className={`${level(c.score)} text-sm`}>
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-medium">{c.name}</span>
        <span className="shrink-0 tabular-nums"><span className="text-muted">{fmt(c.score_year_ago)} → </span>{fmt(c.score)}</span>
      </div>
      <div className="relative my-1.5 h-2.5 rounded-r bg-raised" aria-hidden>
        {c.score != null && <div className="h-full rounded-r bg-(--mark)" style={{ width: `${c.score}%` }} />}
        {c.score_year_ago != null && <div className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: `${c.score_year_ago}%` }} />}
      </div>
    </li>))}</ul>;
}

/** What could make the score wrong, in words. */
function Certainty({ data }: { data: CountryDetail }) {
  const s = data.summary, [low, high] = s.rank_range;
  const unknown = data.categories.flatMap((c) => c.indicators).filter((i) => i.value == null).map((i) => lower(i.short));
  return <Panel title="How sure is this score?" note="It rests on the data that exists and on weights chosen by judgement.">
    <RangeBar s={s} />
    <dl className="mt-4 space-y-3.5 text-sm">
      <div><dt className="font-medium">Missing data</dt><dd className="text-muted">{s.coverage > 0.999 ? "Every indicator has a recent value."
        : <>{pct(1 - s.coverage)} of the score has no data behind it. Filling the gaps could put it anywhere from {fmt(s.bounds[0], 0)} to {fmt(s.bounds[1], 0)}. No data for: {unknown.join(", ")}.</>}</dd></div>
      {s.weight_range[0] != null && <div><dt className="font-medium">Different weights</dt><dd className="text-muted">With other factor weights, 90% of results fall between {fmt(s.weight_range[0], 0)} and {fmt(s.weight_range[1], 0)}{low != null && high != null && (low === high ? `, and the rank stays at ${low}` : `, and the rank between ${low} and ${high}`)}.</dd></div>}
      {data.data_note && <div><dt className="font-medium">Sources</dt><dd className="text-muted">{data.data_note}</dd></div>}
      <div><dt className="font-medium">Not in the score</dt><dd className="text-muted">Share markets, which are shown separately, and credit ratings, which are licensed.</dd></div>
    </dl>
  </Panel>;
}

/** Figures that matter for this market only, such as Taiwan's chip industry. */
function Focus({ data }: { data: CountryDetail }) {
  const f = data.spotlight;
  return f && <Panel title={`What to watch in ${data.summary.name}`} className="lg:col-span-2" note={f.note}>
    <ul className="grid gap-x-10 gap-y-7 sm:grid-cols-2 lg:grid-cols-3">{f.items.map((i) => <li key={i.id} className="flex flex-col">
      <Stat label={i.label}>{i.value}{i.unit && <span className="text-base font-normal tracking-normal text-muted"> {i.unit}</span>}</Stat>
      <p className="mt-1 text-sm text-pretty text-muted">{i.text}</p>
      <p className="mt-1.5 text-note text-muted"><a className="link" href={i.url} target="_blank" rel="noreferrer">{i.source}</a>, <span className="whitespace-nowrap">{day(i.date)}</span></p></li>)}</ul>
    {f.chart && <section className="mt-8 print:break-inside-avoid"><h3 className="text-sm font-medium">{f.chart.title}</h3>
      <p className="mb-2 text-note text-muted">{f.chart.note} <a className="link" href={f.chart.url} target="_blank" rel="noreferrer">{f.chart.source}</a></p>
      <LineChart rows={f.chart.points} digits={0} label={f.chart.title} lines={[{ key: "value", name: f.chart.title, color: "var(--color-series-1)" }]} /></section>}
  </Panel>;
}

const percent = (v: number | null) => (v == null ? "–" : `${signed(v)}%`);

/** Latest daily index, when this copy may show Nasdaq's figures. Hidden on paper: those indexes are for personal use. */
function SharesNow({ iso3, name }: { iso3: string; name: string }) {
  const daily = useApi<EquityAnswer>("/api/equity/daily");
  if (!daily.data && !daily.error) return null;
  if (daily.error || daily.data?.state === "failed" || daily.data?.state === "empty") {
    return <Notice className="lg:col-span-2 print:hidden" role="alert">
      Daily share indexes could not be loaded. The monthly fund figures cover an earlier period.{" "}
      <button type="button" className="link cursor-pointer" onClick={daily.retry}>Try again</button>
    </Notice>;
  }
  if (daily.data?.state !== "ok") return null;
  const market = daily.data.markets.find((m) => m.iso3 === iso3);
  const missing = !daily.data.errors.length && daily.data.missing.includes(name);
  return <Panel title="Share market now" className="lg:col-span-2 print:hidden"
    action={<Link className="link text-sm" to={`/equity?c=${iso3}`}>Compare share markets</Link>}
    note={<>Nasdaq total returns in US dollars through {day(daily.data.end)}. For personal use only. Share prices stay separate from the risk score.</>}>
    {market ? <div className="grid grid-cols-2 gap-x-6 gap-y-6 md:grid-cols-4">
      <Stat label="Last trading day" note={day(daily.data.end)}>{percent(market.performance.day)}</Stat>
      <Stat label="One month" note="In US dollars">{percent(market.performance.month)}</Stat>
      <Stat label="12 months" note={<>All emerging markets: <span className="whitespace-nowrap">{percent(daily.data.benchmark.performance.year)}</span></>}>{percent(market.performance.year)}</Stat>
      <Stat label="This year" note="In US dollars">{percent(market.performance.ytd)}</Stat>
    </div> : <p className="text-sm text-muted">{missing ? `Nasdaq has no daily index for ${name}. The monthly fund figures below still cover it.` : `No daily index is available for ${name}.`}</p>}
  </Panel>;
}

/** Return and risk of the share market, from the fund that stands in for it. */
function Shares({ data }: { data: CountryDetail }) {
  const s = data.shares;
  if (!s) return null;
  const r = s.risk[s.window.id];
  return <Panel title="Monthly fund returns" className="lg:col-span-2" action={<Link className="link text-sm" to={`/equity?c=${data.summary.iso3}`}>Compare share markets</Link>}
    note={<>Not part of the risk score. The <a className="link" href={s.proxy.url} target="_blank" rel="noreferrer">{s.proxy.name}</a> ({s.proxy.ticker}) stands in for the market. Its reports arrive one to four months late, so this ends on {day(s.end)}. Returns include dividends, after the fund's costs. These figures may be published.</>}>
    <div className="grid grid-cols-2 gap-x-6 gap-y-6 md:grid-cols-3 xl:grid-cols-6">
      <Stat label={`Year to ${month(s.end)}`} note={<>In dollars. All emerging markets ({s.benchmark.ticker}): <span className="whitespace-nowrap">{percent(s.benchmark.performance.year)}</span></>}>{percent(s.performance.year)}</Stat>
      <Stat label={`Same, in ${data.currency}`} note="Return in local money">{percent(s.local?.year ?? null)}</Stat>
      <Stat label="Five years" note="Per year, in dollars">{percent(s.performance.five)}</Stat>
      {r && <><Stat label="Volatility" note={`Per year, ${s.window.label.toLowerCase()}`}>{fmt(r.volatility)}%</Stat>
        <Stat label="Largest fall" note={`${month(r.peak)} to ${month(r.trough)}`}>{fmt(r.drawdown)}%</Stat>
        <Stat label="Beta" note={`Move when ${s.benchmark.ticker} moves 1%`}>{fmt(r.beta, 2)}</Stat></>}
    </div>
  </Panel>;
}

function News({ data }: { data: CountryDetail }) {
  const [all, setAll] = useState(false);
  return <Panel title="Latest headlines">
    {data.news.length ? <ul>{data.news.slice(0, all ? undefined : SHOWN).map((n) => <li key={n.url} className="border-t border-line/70 py-3 text-sm first:border-0 first:pt-0"><HeadlineLink n={n} /></li>)}</ul>
      : <p className="text-sm text-muted">No matching headline in the last 30 days.</p>}
    {data.news.length > SHOWN && <button type="button" className="field mt-2" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show ${data.news.length - SHOWN} more`}</button>}
    <NewsNote />
  </Panel>;
}

function Indicator({ i }: { i: IndicatorRow }) {
  return (
    <tr className="border-t border-line/60 align-top">
      <td className="py-2.5 pr-4"><details className="group print:block!"><summary className="decoration-axis underline-offset-[3px] group-open:font-medium hover:underline">{i.short}</summary>
        <p className="mt-1 max-w-prose text-note text-muted">{i.name}, {minus(i.unit)}. {i.why} {i.direction}. Scoring: {i.points.map(([v, s]) => `${fmt(v, Number.isInteger(v) ? 0 : 1)} scores ${s}`).join(", ")}.
          {i.published_at && ` Source updated ${day(i.published_at)}.`}{i.retrieved_at && ` Downloaded ${day(i.retrieved_at)}.`}</p></details></td>
      <td className="num py-2.5 pr-4 whitespace-nowrap">{i.value == null ? "–" : measure(i.value, i.unit)}</td>
      <td className="py-2 pr-4 text-center"><Score value={i.score} /></td>
      <td className="num py-2.5 pr-6">{i.effective_weight ? fmt(i.contribution) : "–"}</td>
      <td className="py-2.5 pr-4 whitespace-nowrap">{i.obs_date && <span className="block">{day(i.obs_date)}</span>}<StatusTag status={i.status} /></td>
      <td className="py-2.5 text-note">{i.source_url ? <a className="link" href={i.source_url} target="_blank" rel="noreferrer">{i.source}</a> : i.source ?? "–"}</td>
    </tr>
  );
}

function IndicatorHistory({ iso3, detail }: { iso3: string; detail: CountryDetail }) {
  const usable = (i: IndicatorRow) => i.status !== "not_connected" && i.status !== "missing";
  const groups = detail.categories.map((c) => ({ name: c.name, rows: c.indicators.filter(usable) })).filter((g) => g.rows.length);
  const options = groups.flatMap((g) => g.rows);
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
    <Panel title="History of one indicator" className="lg:col-span-2" note={projected ? "The dashed line is the source's own projection. It is never scored." : undefined}
      action={<label className="text-sm text-muted">Indicator <select className="field ml-1 max-w-60" value={chosen} onChange={(e) => setId(e.target.value)}>
        {groups.map((g) => <optgroup key={g.name} label={g.name}>{g.rows.map((o) => <option key={o.id} value={o.id}>{o.short}</option>)}</optgroup>)}</select></label>}>
      {error ? <p className="text-sm text-muted">{error}</p> : !data ? <Loading /> : <>
        <p className="mb-1 text-sm text-muted">{data.name}, {minus(data.unit)}</p>
        <LineChart rows={rows} label={`${data.name} history`} digits={decimals(data.unit)} lines={[
          { key: "value", name: "Actual or estimate", color: "var(--color-series-1)" },
          ...(projected ? [{ key: "projection", name: "Projection", color: "var(--color-muted)", dashed: true }] : [])]} />
      </>}
    </Panel>
  );
}

/** Emerging or developed: the index providers do not always agree. */
export function Classes({ rows }: { rows: ClassRow[] }) {
  return <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm text-muted">{rows.map((c) => <li key={c.id} title={c.note ?? undefined}>
    {c.provider}: <a className="link" href={c.url} target="_blank" rel="noreferrer">{c.class_name}</a>{c.since && ` since ${c.since}`}</li>)}</ul>;
}

export default function Country({ markets }: { markets: Market[] }) {
  const iso3 = useParams().iso3 ?? "";
  const navigate = useNavigate();
  const { data, error, retry } = useApi<CountryDetail>(`/api/countries/${encodeURIComponent(iso3)}`);
  const [line, setLine] = useState("score");
  const [period, setPeriod] = useState("30");
  if (error) return <Failure message={error} retry={retry} />;
  if (!data) return <Loading />;
  const s = data.summary, recent = period === "30";
  const lineName = data.categories.find((c) => c.id === line)?.name ?? "Overall score";
  return (
    <Bands value={data.bands}><div className="grid grid-cols-1 gap-7 lg:grid-cols-2">
      <div className="lg:col-span-2">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 text-sm">
          <p className="text-muted"><Link className="link" to="/">Overview</Link> / {s.region}</p>
          <div className="flex flex-wrap items-center gap-2">
            {markets.length > 0 && <select aria-label="Switch market" className="field" value={iso3} onChange={(e) => navigate(`/country/${e.target.value}`)}>
              {[...markets].sort((a, b) => a.name.localeCompare(b.name)).map((c) => <option key={c.iso3} value={c.iso3}>{c.name}</option>)}</select>}
            <Link className="field inline-flex items-center gap-2" to={`/country/${iso3}/report`}><FileText aria-hidden size={15} />Printable report</Link>
          </div>
        </div>
        <h1 className="page-title">{s.name}</h1>
        <p className="lead mt-2">{data.text}</p>
        <Classes rows={data.classes} />
        {data.score_note && <Notice className="mt-4 max-w-[90ch]">{data.score_note}</Notice>}
      </div>

      <section aria-label="Summary" className="surface grid items-center gap-x-12 gap-y-6 p-5 sm:p-6 lg:col-span-2 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
          <Stat label="Risk score" note={<Band band={s.band} />}>{fmt(s.score)}{s.score != null && <span className="text-base font-normal text-muted"> / 100</span>}</Stat>
          <Stat label="Rank" note={s.included ? "1 is the highest risk" : "Not on the emerging list"}>{s.rank ?? "–"}{s.included && <span className="text-base font-normal tracking-normal text-muted"> of {data.ranked}</span>}</Stat>
          <Stat label="30 days" note={s.change_30d == null ? "No like-for-like score" : "Change in points"}><Change value={s.change_30d} /></Stat>
          <Stat label="12 months" note={s.coverage_changed ? "Data changed too" : "Change in points"}><Change value={s.change_12m} /></Stat>
        </div>
        <div>
          <Scale score={s.score} before={s.score_year_ago} label={`${s.name} risk score`} />
          <p aria-hidden className="mt-2 flex gap-4 text-note text-muted">
            <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-ink" />Today</span>
            {s.score_year_ago != null && <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full border-2 border-ink" />12 months ago</span>}</p>
          <div className="mt-3"><ScoreGuide /></div>
        </div>
      </section>

      <Panel title="How the score adds up" note="Multiply each factor's score by its weight to get its points. Add the points for the overall score.">
        <FactorBreakdown data={data} />
        <details className="mt-3 text-note">
          <summary className="link inline">Compare factor scores with last year</summary>
          <p className="my-3 text-muted">Each bar shows today's score out of 100. The thin mark shows the score 12 months ago.</p>
          <FactorHistory rows={data.categories} />
        </details>
      </Panel>
      <Panel title="What moved the score"
        action={<Segments label="Period" options={[["30", "30 days"], ["12", "12 months"]]} value={period} change={setPeriod} />}
        note={`Since ${day(recent ? data.month_ago : data.year_ago)}. Orange raised the score, blue lowered it.`}>
        {recent && s.change_30d == null ? <p className="text-sm text-muted">The available data changed in the last 30 days, or one of the two scores is missing, so the dates cannot be compared.</p>
          : <Movers rows={(recent ? data.month_movers : data.movers).slice(0, 6)} />}
      </Panel>

      <SharesNow iso3={s.iso3} name={s.name} />
      <Focus data={data} />
      <Shares data={data} />
      <News data={data} />
      <Certainty data={data} />
      <div className="min-w-0 empty:hidden lg:col-span-2"><Briefing iso3={iso3} /></div>

      <Panel title="Score history" note="Uses today's revised data, not what was known at the time."
        action={<label className="text-sm text-muted">Show <select className="field ml-1" value={line} onChange={(e) => setLine(e.target.value)}>
          <option value="score">Overall score</option>{data.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>}>
        <LineChart rows={data.history as Row[]} scores label={`${lineName} history for ${s.name}`}
          lines={[{ key: line, name: lineName, color: "var(--color-series-1)" }]} />
      </Panel>
      <Panel title={`${data.currency} against the US dollar`} note={`Value of one ${data.currency} in dollars, with five years ago set to 100. A falling line means the currency lost value.${data.fx_note ? ` ${data.fx_note}` : ""}`}>
        <LineChart rows={data.fx} label={`US dollar value of ${data.currency}`} lines={[{ key: "value", name: data.currency, color: "var(--color-series-1)" }]} />
      </Panel>

      <Panel title="Every indicator behind the score" className="lg:col-span-2" note="The points add up to the overall score. Select an indicator to see what it measures and how it is scored.">
        <Scroll label="Indicators"><table className="w-full min-w-3xl text-sm">
          <thead><tr className="text-note"><th className="pr-4">Indicator</th><th className="num pr-4">Latest value</th><th className="pr-4 text-center">Score</th>
            <th className="num pr-6">Points added</th><th className="pr-4">Date</th><th>Source</th></tr></thead>
          {data.categories.map((c) => <tbody key={c.id}>
            <tr className="border-t border-line"><th colSpan={2} scope="rowgroup" className="bg-raised/60 py-2 pl-2 text-ink">{c.name}</th>
              <td className="bg-raised/60 pr-4 text-center"><Score value={c.score} digits={1} /></td>
              <td className="num bg-raised/60 pr-6 font-semibold">{fmt(c.score == null ? null : c.contribution)}</td>
              <td colSpan={2} className="bg-raised/60 text-note text-muted">{c.effective_weight != null && `Weight ${factorWeight(c.effective_weight)}`}</td></tr>
            {c.indicators.map((i) => <Indicator key={i.id} i={i} />)}</tbody>)}
          <tfoot><tr className="border-t border-line font-semibold"><td className="py-2.5" colSpan={3}>Overall score</td><td className="num pr-6">{fmt(s.score)}</td><td colSpan={2} /></tr></tfoot>
        </table></Scroll>
      </Panel>
      <IndicatorHistory iso3={iso3} detail={data} />
    </div></Bands>
  );
}
