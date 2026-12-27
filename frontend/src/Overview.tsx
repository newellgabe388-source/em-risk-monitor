import { ArrowRight } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { type Market, type Num, type Overview as Data, type PortfolioData, type ScenarioData, useApi } from "./api";
import DailyMarkets from "./DailyMarkets";
import Global from "./Global";
import { money, useHoldings, WORDS } from "./holdings";
import Ranking from "./Ranking";
import RiskTable from "./RiskTable";
import { Band, BandKey, Change, day, fmt, FxNote, HeadlineLink, month, Movers, NewsNote, Panel, pct, ScoreGuide, Segments, signed, Sources, split, Stat } from "./ui";
import { ListSwitch } from "./weights";
import WorldMap from "./WorldMap";

function More({ to, children }: { to: string; children: React.ReactNode }) {
  return <Link to={to} className="inline-flex items-center gap-1.5 text-sm font-medium text-accent hover:underline">{children}<ArrowRight aria-hidden size={15} /></Link>;
}

/** The average score at each month-end, drawn small. The numbers beside it carry the reading. */
function Trend({ values, dates }: { values: Num[]; dates: string[] }) {
  const known = values.filter((v) => v != null);
  if (known.length < 2) return null;
  const low = Math.min(...known), high = Math.max(...known);
  const x = (i: number) => 4 + (i * 142) / (values.length - 1), y = (v: number) => (high === low ? 24 : 42 - (36 * (v - low)) / (high - low));
  const line = values.map((v, i) => (v == null ? "" : `${values[i - 1] == null ? "M" : "L"}${x(i)} ${y(v)}`)).join(" ");
  const last = values.at(-1);
  return <figure className="shrink-0">
    <svg viewBox="0 0 150 48" className="w-36" role="img" aria-label={`Average score from ${day(dates[0])} to ${day(dates.at(-1)!)}: lowest ${fmt(low)}, highest ${fmt(high)}`}>
      <path d={line} fill="none" stroke="var(--color-ink)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      {last != null && <circle cx={x(values.length - 1)} cy={y(last)} r={4} fill="var(--color-ink)" />}
    </svg>
    <figcaption className="flex justify-between text-xs text-muted"><span>{month(dates[0])}</span><span>{month(dates.at(-1)!)}</span></figcaption>
  </figure>;
}

/** Daily observations have their own dates. The country score is calculated as of today. */
function Summary({ data }: { data: Data }) {
  const { monitor: m, classification: list } = data;
  const [active, setActive] = useState<string | null>(null);
  const [view, setView] = useState("daily");
  const shared = { active, setActive };
  const ranking = { ...shared, countries: data.countries, list: list.short };
  return <div className="grid min-w-0 grid-cols-1 gap-5">
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
      <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1">
        <h1 className="page-title">Daily market overview</h1>
        <p className="text-sm text-muted">Risk in {split(data.countries)[0].length} emerging markets · Scores for {day(data.as_of)}</p>
      </div>
      <ListSwitch value={list.id} options={list.options} />
    </div>
    <div className="grid min-w-0 grid-cols-1 items-stretch gap-5 lg:grid-cols-[minmax(0,1.04fr)_minmax(0,1fr)]">
      <section className="surface p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <h2 className="text-lg font-semibold">Markets</h2>
          <Segments label="Market view" value={view} change={setView} options={[["daily", "Daily moves"], ["year", "12-month risk"]]} />
        </div>
        {view === "daily" ? <DailyMarkets data={data} {...shared} /> : <>
          <p className="mb-4 text-sm leading-relaxed text-muted"><strong className="font-medium text-ink">{data.summary.title}.</strong> {data.summary.text}</p>
          <div className="mb-3"><ScoreGuide /></div>
          <Ranking {...ranking} />
        </>}
      </section>
      <section className="surface flex flex-col justify-between gap-4 p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Average risk score</h2>
            <p className="mt-1 flex flex-wrap items-baseline gap-x-2 text-sm text-muted">
              <strong className="text-[28px] leading-tight font-semibold tracking-tight text-ink tabular-nums">{fmt(m.average)}</strong>
              out of 100 <Band band={m.average_band} />
            </p>
            {m.average_change_12m != null && <p className="mt-1 text-note text-muted"><Change value={m.average_change_12m} /> points in 12 months</p>}
          </div>
          <Trend values={m.trend} dates={m.trend_dates} />
        </div>
        <div className="space-y-3">
          <WorldMap {...ranking} annual={view === "year"} />
          <BandKey />
        </div>
        <div className="border-t border-line pt-4">
          <LookFirst data={data} />
          <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2">
            <More to="/methodology">How scores work</More><More to="/portfolio">Portfolio impact</More>
          </div>
        </div>
      </section>
    </div>
  </div>;
}

/** Why a market is worth opening first, in words. */
function reasons(c: Market) {
  return c.signals.map((s) => s === "level" ? `${c.band} risk band` : s === "rise" ? `Score up ${fmt(c.change_30d)} points in 30 days`
    : `${c.currency} ${signed(c.fx_moves[5])}% against the dollar in five trading days`);
}

function LookFirst({ data }: { data: Data }) {
  const m = data.monitor, [emerging] = split(data.countries);
  const flagged = emerging.filter((c) => c.signals.length);
  const noted = emerging.filter((c) => c.score_note && !c.signals.length);
  const cards = [...flagged, ...noted, ...emerging.filter((c) => !c.signals.length && !c.score_note && c.score != null)].slice(0, Math.max(3, flagged.length + noted.length));
  if (!cards.length) return <p>{data.summary.title}</p>;
  return <section aria-label="Markets to look at first">
    <h3 className="mb-1 font-semibold">Markets to look at first</h3>
    <ul className="divide-y divide-line/70">{cards.map((c) => <li key={c.iso3} className="py-2 text-note">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <Link className="min-w-24 text-sm font-semibold hover:text-accent hover:underline" to={`/country/${c.iso3}`}>{c.name}</Link>
        <span className={c.signals.length ? "font-medium text-worse" : "text-muted"}>
          {c.signals.length ? reasons(c).join(". ") : c.score_note ? "Risk outside the score" : "Next highest score"}
        </span>
      </div>
      {c.main_factor && !c.score_note && <p className="mt-1 text-muted">Largest contributor · {c.main_factor.covers} ({fmt(c.main_factor.contribution)} points)</p>}
      {c.score_note && <p className="mt-1 text-pretty text-muted">{c.score_note}</p>}
    </li>)}</ul>
    <details className="mt-1 text-note text-muted">
      <summary className="link inline">How markets are selected</summary>
      <p className="mt-2">A market appears here if risk is Elevated or High, its score rises {m.rise_threshold} points in 30 days, or its currency falls {m.fall_threshold}% over five trading days. We also show known risks outside the score, then the next highest scores if fewer than three markets qualify.</p>
    </details>
  </section>;
}

function News({ data }: { data: Data }) {
  const [emerging] = split(data.countries), days = emerging.some((c) => c.headline);
  return <Panel title="In the news" id="news" note="One headline for each market: from its newest day, the one that mentions the most risk topics.">
    {days ? <ul className="grid gap-x-12 lg:grid-cols-2">{emerging.map((c) => <li key={c.iso3} className="grid gap-x-4 gap-y-0.5 border-t border-line/70 py-3.5 text-sm sm:grid-cols-[6.5rem_1fr]">
      <Link className="font-semibold hover:text-accent hover:underline" to={`/country/${c.iso3}`}>{c.name}</Link>
      <div>{c.headline ? <HeadlineLink n={c.headline} /> : <span className="text-muted">No matching headline in the last 30 days.</span>}</div>
    </li>)}</ul> : <p className="text-sm text-muted">No headlines have been collected yet. They arrive on their own while the server runs.</p>}
    <NewsNote />
  </Panel>;
}

function Currencies({ data }: { data: Data }) {
  const [n, setN] = useState(1);
  const m = data.monitor;
  const change = (c: Market) => c.fx_moves[n];
  const rows = [...split(data.countries)[0]].sort((a, b) => (change(a) ?? Infinity) - (change(b) ?? Infinity));
  const largest = Math.max(0.01, ...rows.map((c) => Math.abs(change(c) ?? 0)));
  const failed = data.sources.some((s) => m.fx_sources.some((x) => x.name === s.source) && s.status !== "ok");
  const missing = m.fx_stale || !m.fx_end || !m.fx_starts[n];
  return <Panel title="Currencies against the US dollar" className="flex flex-col"
    note={missing ? undefined : <>{day(m.fx_starts[n])} to {day(m.fx_end)}. Left means the currency lost value.{failed && <span className="text-warn"> The last download failed.</span>}</>}
    action={<Segments label="Trading days" value={n} change={setN} options={[[1, "1 day"], [5, "5 days"], [20, "20 days"]]} />}>
    {missing ? <p className="py-8 text-center text-sm text-warn">
      {m.fx_stale ? `The last daily rates are from ${day(m.fx_end)}, more than five days ago, so no change is shown.` : "There are too few daily rates to show this period."}</p>
      : <ul className="grid grow auto-rows-fr">{rows.map((c) => {
        const v = change(c);
        return <li key={c.iso3} className="relative grid min-h-8 grid-cols-[6.4rem_2.4rem_1fr_4rem] items-center gap-x-2 text-sm hover:bg-raised">
          <Link className="truncate font-medium after:absolute after:inset-0 hover:text-accent" to={`/country/${c.iso3}`}>{c.name}</Link>
          <span className="text-note text-muted">{c.currency}</span>
          <span aria-hidden className="relative h-full"><span className="absolute inset-y-0 left-1/2 w-px bg-axis" />
            {v != null && <span className={`absolute top-1/2 h-3 -translate-y-1/2 ${v < 0 ? "right-1/2 rounded-l bg-up" : "left-1/2 rounded-r bg-down"}`} style={{ width: `${(Math.abs(v) / largest) * 50}%` }} />}</span>
          <span className="text-right tabular-nums">{v == null ? <span className="text-muted">No rate</span> : `${signed(v, 2)}%`}</span>
        </li>;
      })}</ul>}
    <p className="mt-4 text-note text-muted"><FxNote fx={m} /></p>
  </Panel>;
}

/** The step from country risk to money, on what was last chosen on the portfolio page. */
function Fund() {
  const { mode, request, amount, example } = useHoldings();
  const body = request(), own = mode === "own";
  const mix = useApi<PortfolioData>(body && "/api/portfolio", body).data;
  const tests = useApi<ScenarioData>(body && "/api/scenarios", body).data;
  const worst = tests?.scenarios.filter((s) => s.impact != null).sort((a, b) => a.impact! - b.impact!)[0];
  const effect = (percent: Num, usd: Num) => (usd == null ? percent == null ? "Not available" : `${signed(percent, 2)}%` : money(usd));
  return <Panel title="What it could mean for a fund"
    note={!body ? "Enter how a fund is split across these markets to see its risk score, currency effect and stress tests."
      : !own ? mix && <><strong className="font-semibold">{mix.basis.status}.</strong> {mix.basis.what}</>
      : <>{example ? "Example: " : "Your mix: "}{mix && (example ? `a $100 billion fund with 1% in each of the ${mix.held} markets.` : `${fmt(mix.total, 1)}% of a ${amount ? `$${fmt(amount, amount % 1 ? 1 : 0)} billion ` : ""}fund in ${mix.held} market${mix.held === 1 ? "" : "s"}.`)}</>}
    action={<Link to="/portfolio" className="primary">{!own ? "Open the portfolio" : body && !example ? "Edit the mix" : "Try your own mix"}</Link>}>
    {mix && <div className="grid gap-6 sm:grid-cols-3">
      <Stat label={`Risk score of ${WORDS[mode].it}`} note={mix.scored_share < 1 ? `${pct(mix.scored_share)} of the holdings have a score` : <>Equal split: {fmt(mix.equal_weight_score)}</>}>{fmt(mix.score)}</Stat>
      <Stat label="Currency effect, five trading days" note={mix.fx.covered_share < 1 ? `Covers ${pct(mix.fx.covered_share)} of the holdings` : `To ${day(mix.fx.end)}`}>{effect(mix.fx.bps == null ? null : mix.fx.bps / 100, mix.fx.usd_m)}</Stat>
      {worst && <Stat label="Largest loss in the stress tests" note={worst.name}>{effect(worst.impact, worst.usd_m)}</Stat>}
    </div>}
    {body && <p className="mt-5 flex flex-wrap items-center justify-between gap-3 text-note text-muted"><span>{own && "Hypothetical. "}The stress tests are not forecasts.</span><More to="/scenarios">See all stress tests</More></p>}
  </Panel>;
}

export default function Overview({ data }: { data: Data }) {
  return (
    <div className="grid grid-cols-1 gap-7">
      <Summary data={data} />
      <RiskTable data={data} />
      <News data={data} />
      <div className="grid min-w-0 grid-cols-1 gap-7 lg:grid-cols-2">
        <Currencies data={data} />
        <Panel title="Biggest changes in 12 months" note="The indicators that moved a market's score the most.">
          <Movers rows={data.movers.slice(0, 5)} showCountry />
        </Panel>
      </div>
      <Fund />
      <Global />
      <Panel title="Data status" id="data" note="When each source was last downloaded, and how recent its newest figure is.">
        <Sources rows={data.sources} />
      </Panel>
    </div>
  );
}
