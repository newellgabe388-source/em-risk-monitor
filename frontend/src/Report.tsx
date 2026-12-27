import { Link, useParams } from "react-router-dom";
import { type BriefingData, type CountryDetail, useApi } from "./api";
import { BriefingText, FactSource, factText } from "./Briefing";
import FactorBreakdown from "./FactorBreakdown";
import LineChart, { type Row } from "./LineChart";
import { Band, Bands, Change, day, Failure, fmt, Loading, Movers, Panel, pct, Scale, Stat } from "./ui";
import { useWeights } from "./weights";

const GROUPS = [["score", "Scores"], ["indicator", "Indicators"], ["gap", "Gaps and notes"], ["exposure", "Measured exposures"],
  ["shares", "Share market, not in the score"], ["news", "Reported headlines"]];

/** One country on paper. "Save as PDF" in the browser's print window makes the file. */
export default function Report() {
  const iso3 = useParams().iso3 ?? "";
  const code = encodeURIComponent(iso3);
  const { query, weights } = useWeights();
  const { data, error, retry } = useApi<CountryDetail>(`/api/countries/${code}`);
  const extra = useApi<BriefingData>(`/api/countries/${code}/briefing`);
  if (error || extra.error) return <Failure message={error ?? extra.error!} retry={() => { retry(); extra.retry(); }} />;
  if (!data || !extra.data) return <Loading />;
  const s = data.summary, { facts, briefing } = extra.data;
  return (
    <Bands value={data.bands}><article className="mx-auto grid max-w-4xl grid-cols-1 gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm print:hidden">
        <Link className="link" to={`/country/${iso3}`}>Back to {s.name}</Link>
        <div className="flex flex-wrap gap-2">
          <a className="field" href={`/api/countries/${code}/data.csv${query && `?${query}`}`} download>Download data (CSV)</a>
          <button type="button" className="primary py-1.5!" onClick={() => window.print()}>Print or save as PDF</button>
        </div>
      </div>
      <div><p className="mb-1 text-sm font-medium text-muted">Emerging Markets Risk Monitor, {day(data.as_of)}</p>
        <h1 className="page-title">{s.name}: country risk report</h1>
        <p className="lead mt-2">{data.text}</p></div>

      <Panel title="Summary" note={weights ? "Uses custom factor weights." : "Uses the default factor weights. A higher score means more risk."}>
        <div className="mb-4 grid grid-cols-2 gap-5 sm:grid-cols-4">
          <Stat label="Risk score" note={<Band band={s.band} />}>{fmt(s.score)}</Stat>
          <Stat label="Rank" note={s.included ? `Of ${data.ranked}, 1 is the highest risk` : "Not on the emerging list"}>{s.rank ?? "–"}</Stat>
          <Stat label="12-month change" note={s.coverage_changed ? "Data availability changed too" : "Points"}><Change value={s.change_12m} /></Stat>
          <Stat label="Data available" note="Share of the score">{pct(s.coverage)}</Stat>
        </div>
        <Scale score={s.score} before={s.score_year_ago} range={s.bounds} label={`${s.name} risk score`} />
        <p className="mt-2 text-note text-muted">Filled dot: today. Hollow dot: 12 months ago. Shaded: the range that missing data allows. It runs from {fmt(s.bounds[0], 0)} to {fmt(s.bounds[1], 0)}.{s.weight_range[0] != null && ` Other factor weights give ${fmt(s.weight_range[0], 0)} to ${fmt(s.weight_range[1], 0)} in 90% of cases.`}</p>
        <div className="mt-5"><FactorBreakdown data={data} report /></div>
      </Panel>
      <Panel title="Score history" note="Uses today's revised data, not what was known at the time.">
        <LineChart rows={data.history as Row[]} scores label={`Score history for ${s.name}`} lines={[{ key: "score", name: "Overall score", color: "var(--color-series-1)" }]} />
      </Panel>
      <Panel title="What moved the score in 12 months"><Movers rows={data.movers.slice(0, 5)} /></Panel>
      {briefing && <Panel title="AI-written interpretation" note="Separate from the measured results. The numbers in brackets refer to the evidence below."><BriefingText briefing={briefing} facts={facts} printed /></Panel>}
      <Panel title="Evidence" className="print:break-inside-auto">
        {GROUPS.map(([kind, title]) => {
          const rows = facts.filter((f) => f.kind === kind);
          return rows.length > 0 && <section key={kind} className="mb-5"><h3 className="text-sm font-semibold">{title}</h3>
            <ul className="mt-1.5 space-y-1.5">{rows.map((f) => (
              <li key={f.id} id={f.id} className="flex gap-3 text-sm"><span className="num w-7 shrink-0 text-muted">{f.id}</span><span>{factText(f)} <FactSource f={f} /></span></li>))}</ul></section>;
        })}
      </Panel>
      <Panel title="How to read this">
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted">
          <li>The score combines public indicators with weights and curves chosen by judgement. It is not a probability, a forecast or an expected loss.</li>
          <li>Most indicators are annual and arrive with a lag. Dates are shown beside every value.</li>
          <li>Independent educational research, not affiliated with any institution. Nothing here is investment advice. The sources are credited in full under <Link className="link" to="/methodology#credits">Credits and licences</Link>.</li>
        </ul>
      </Panel>
    </article></Bands>
  );
}
