import { Link, useParams } from "react-router-dom";
import { type BriefingData, type CountryDetail, useApi } from "./api";
import { BriefingText, FactSource } from "./Briefing";
import LineChart, { type Row } from "./LineChart";
import { Band, day, Failure, fmt, Loading, Movers, Panel, pct, RangeBar, signed } from "./ui";
import { useWeights } from "./weights";

const GROUPS = [["score", "Scores"], ["indicator", "Indicators"], ["exposure", "Measured exposures"], ["news", "Reported headlines"], ["gap", "Gaps and notes"]];

/** One country on paper. "Save as PDF" in the browser's print window makes the file. */
export default function Report() {
  const iso3 = useParams().iso3 ?? "";
  const code = encodeURIComponent(iso3);
  const { query } = useWeights();
  const { data, error, retry } = useApi<CountryDetail>(`/api/countries/${code}`);
  const extra = useApi<BriefingData>(`/api/countries/${code}/briefing`);
  if (error || extra.error) return <Failure message={error ?? extra.error!} retry={() => { retry(); extra.retry(); }} />;
  if (!data || !extra.data) return <Loading />;
  const s = data.summary, { facts, briefing } = extra.data;
  return (
    <article className="mx-auto grid max-w-4xl grid-cols-1 gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm print:hidden">
        <Link className="link" to={`/country/${iso3}`}>Back to {s.name}</Link>
        <div className="flex flex-wrap gap-2">
          <button className="field cursor-pointer hover:border-accent" onClick={() => window.print()}>Print or save as PDF</button>
          <a className="field hover:border-accent" href={`/api/countries/${code}/data.csv${query && `?weights=${query}`}`} download>Download data (CSV)</a>
        </div>
      </div>
      <div><h1 className="text-2xl font-semibold">{s.name}: country risk report</h1>
        <p className="mt-1 text-sm text-muted">Scored on {day(data.as_of)}. Higher means more measured risk. {query ? "Uses custom category weights." : "Uses the default category weights."}</p></div>

      <Panel title="Summary">
        <div className="grid gap-5 sm:grid-cols-2">
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
            <dt className="text-muted">Risk score</dt><dd className="font-semibold">{fmt(s.score)} of 100, <Band band={s.band} /></dd>
            <dt className="text-muted">Rank</dt><dd>{s.rank ?? "–"} (1 = highest risk)</dd>
            <dt className="text-muted">12-month change</dt><dd>{signed(s.change_12m)}{s.coverage_changed && ", partly from changed data availability"}</dd>
            <dt className="text-muted">Coverage</dt><dd>{pct(s.coverage)} of model weight</dd>
          </dl>
          <div className="text-sm"><RangeBar s={s} /><p className="mt-1 text-xs text-muted">Missing data alone allows {fmt(s.bounds[0], 0)} to {fmt(s.bounds[1], 0)}. Varying the category weights gives {fmt(s.weight_range[0], 0)} to {fmt(s.weight_range[1], 0)}.</p></div>
        </div>
        <table className="mt-5 w-full text-sm">
          <thead><tr className="border-b border-line"><th className="py-1.5 pr-4">Category</th><th className="num pr-4">Weight</th><th className="num pr-4">Score</th><th className="num">12 months ago</th></tr></thead>
          <tbody>{data.categories.map((c) => <tr key={c.id} className="border-b border-line/60"><td className="py-1.5 pr-4">{c.name}</td><td className="num pr-4">{pct(c.weight)}</td><td className="num pr-4">{fmt(c.score)}</td><td className="num">{fmt(c.score_year_ago)}</td></tr>)}</tbody>
        </table>
      </Panel>
      <Panel title="What moved the score in 12 months" className="break-inside-avoid"><Movers rows={data.movers.slice(0, 5)} /></Panel>
      <Panel title="Score history" className="break-inside-avoid" note="Uses today's revised data, not what was known at the time.">
        <LineChart rows={data.history as Row[]} domain={[0, 100]} label={`Score history for ${s.name}`} lines={[{ key: "score", name: "Overall score", color: "var(--color-series-1)" }]} />
      </Panel>
      {briefing && <Panel title="AI-written interpretation" className="break-inside-avoid" note="Separate from the measured results. Bracketed numbers refer to the evidence below."><BriefingText briefing={briefing} facts={facts} printed /></Panel>}
      <Panel title="Evidence">
        {GROUPS.map(([kind, title]) => {
          const rows = facts.filter((f) => f.kind === kind);
          return rows.length > 0 && <section key={kind} className="mb-4"><h3 className="text-sm font-semibold">{title}</h3>
            <ul className="mt-1 space-y-1.5">{rows.map((f) => (
              <li key={f.id} id={f.id} className="flex gap-3 text-sm"><span className="num w-7 shrink-0 text-muted">{f.id}</span><span>{f.text} <FactSource f={f} /></span></li>))}</ul></section>;
        })}
      </Panel>
      <Panel title="How to read this">
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted">
          <li>The score combines public indicators with weights and curves chosen by judgement. It is not a probability, a forecast or an expected loss.</li>
          <li>Most indicators are annual and arrive with a lag. Dates are shown beside every value.</li>
          <li>Nothing here is investment advice.</li>
        </ul>
      </Panel>
    </article>
  );
}
