import { Link } from "react-router-dom";
import { type Overview as Data, useApi } from "./api";
import Global from "./Global";
import { Band, Failure, fmt, Headlines, Loading, Movers, Panel, pct, RangeBar, Scroll, signed, Sources } from "./ui";
import WorldMap from "./WorldMap";

const range = ([a, b]: [number | null, number | null]) => (a == null || b == null ? "–" : a === b ? `${a}` : `${a}–${b}`);

export default function Overview() {
  const { data, error, retry } = useApi<Data>("/api/overview");
  if (error) return <Failure message={error} retry={retry} />;
  if (!data) return <Loading />;
  return (
    <div className="relative grid gap-4 xl:grid-cols-3">
      <h1 className="sr-only">Overview</h1>
      <Panel title="Measured country risk" className="xl:col-span-2" note="Brighter means more measured risk. Select a country to see why.">
        <WorldMap countries={data.countries} />
      </Panel>
      <Panel title="Largest changes over 12 months" note="Indicators that moved a country's score most. Red raised it, blue lowered it. Countries whose data availability changed are left out.">
        <Movers rows={data.movers.slice(0, 4)} showCountry />
      </Panel>
      <Panel title="Ranking" className="xl:col-span-3"
        note="Rank 1 is the highest measured risk. When two rank ranges overlap, the data does not clearly separate the countries.">
        <Scroll label="Country ranking">
          <table className="w-full min-w-3xl text-sm">
            <thead><tr className="border-b border-line">
              <th className="num w-10 py-2 pr-4">Rank</th><th className="pr-4">Country</th><th className="num pr-4">Score</th>
              <th className="pr-4">Band</th><th className="w-1/4 pr-4">Uncertainty (0–100)</th><th className="num pr-4">Rank range</th>
              <th className="num pr-4">12-month change</th><th className="num">Coverage</th></tr></thead>
            <tbody>{data.countries.map((c) => (
              <tr key={c.iso3} className="border-b border-line/60 hover:bg-raised/50">
                <td className="num py-2 pr-4">{c.rank ?? "–"}</td>
                <td className="pr-4"><Link className="link" to={`/country/${c.iso3}`}>{c.name}</Link></td>
                <td className="num pr-4 font-semibold">{fmt(c.score)}</td>
                <td className="pr-4"><Band band={c.band} /></td>
                <td className="pr-4"><RangeBar s={c} /></td>
                <td className="num pr-4">{range(c.rank_range)}</td>
                <td className="num pr-4">{signed(c.change_12m)}{c.coverage_changed && <span title="Different indicators had data on the two dates, so part of this change is not a change in risk."> *</span>}</td>
                <td className="num">{pct(c.coverage)}</td>
              </tr>))}</tbody>
          </table>
        </Scroll>
        <p className="mt-3 text-xs text-muted">
          Dot: score. Thick bar: 90% of results when every weight is varied by up to ±50%. Thin line: the score if all missing data were best or worst case.
          {data.countries.some((c) => c.coverage_changed) && " * Data availability also changed, so part of the move is not a change in risk."}
        </p>
      </Panel>
      <Global className="xl:col-span-3" />
      <Panel title="Latest reported headlines" className="xl:col-span-3" note="Up to two per country, newest first."><Headlines rows={data.news} showCountry /></Panel>
      <Panel title="Data freshness" className="xl:col-span-3"><Sources rows={data.sources} /></Panel>
    </div>
  );
}
