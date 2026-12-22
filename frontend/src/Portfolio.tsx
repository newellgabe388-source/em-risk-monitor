import { Link } from "react-router-dom";
import { type Overview, type PortfolioData, useApi } from "./api";
import { useDebounced, useHoldings } from "./holdings";
import { Band, bandColor, Failure, fmt, Loading, Panel, pct, Scroll } from "./ui";

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return <div><p className="text-sm text-muted">{label}</p><p className="text-2xl font-semibold">{value}</p><p className="text-xs text-muted">{note}</p></div>;
}

function Pair({ a, b, max }: { a: number; b: number | null; max: number }) {
  return (
    <div className="space-y-0.5" aria-hidden>
      <div className="h-2 rounded-r bg-series-1" style={{ width: `${(a / max) * 100}%` }} />
      <div className="h-2 rounded-r bg-series-2" style={{ width: `${((b ?? 0) / max) * 100}%` }} />
    </div>
  );
}

function Results({ data }: { data: PortfolioData }) {
  const max = Math.max(...data.countries.flatMap((c) => [c.share, c.risk_share ?? 0]));
  const partial = data.scored_share < 0.9999;
  return <>
    <section aria-label="Summary" className="grid grid-cols-2 gap-5 rounded-lg border border-line bg-panel p-5 lg:grid-cols-4 xl:col-span-2">
      <Stat label="Exposure-weighted score" value={fmt(data.score)}
        note={data.score == null ? "No held country has a score" : `Missing data alone allows ${fmt(data.bounds[0], 0)} to ${fmt(data.bounds[1], 0)}`} />
      <Stat label="All countries, equal weights" value={fmt(data.equal_weight_score)} note="A neutral point of comparison" />
      <Stat label="Effective number of countries" value={fmt(data.effective_countries)} note={`${data.held} held. HHI ${fmt(data.hhi, 2)}`} />
      <Stat label="Three largest" value={pct(data.top3_share)} note="Share of the weight you entered" />
    </section>
    <p className="text-sm text-muted xl:col-span-2">
      The weighted score is an average of country scores. It is not volatility, value at risk or an expected loss, and it gives no credit for diversification.
      {data.rest > 0.005 && ` The other ${fmt(data.rest)}% of the portfolio is not analysed.`}
      {partial && ` Only ${pct(data.scored_share)} of the entered weight has a score; the rest is left out of the average.`}
    </p>
    <Panel title="Where the weighted risk comes from" note="A country whose second bar is longer adds more measured risk than its weight suggests.">
      <ul className="mb-3 flex gap-4 text-sm text-muted">
        <li className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-sm bg-series-1" />Share of weight</li>
        <li className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-sm bg-series-2" />Share of weighted score</li>
      </ul>
      <ul className="space-y-3">{data.countries.map((c) => (
        <li key={c.iso3} className="text-sm">
          <div className="mb-1 flex justify-between gap-3"><Link className="link" to={`/country/${c.iso3}`}>{c.name}</Link>
            <span className="num">{pct(c.share)} / {c.risk_share == null ? "not scored" : pct(c.risk_share)}</span></div>
          <Pair a={c.share} b={c.risk_share} max={max} />
        </li>))}</ul>
    </Panel>
    <div className="grid min-w-0 content-start gap-4">
      <Panel title="Exposure by region">
        <ul className="space-y-3">{data.regions.map((r) => (
          <li key={r.region} className="text-sm"><div className="mb-1 flex justify-between"><span>{r.region}</span><span className="num">{pct(r.share)}</span></div>
            <div className="h-2.5 rounded-r bg-series-1" aria-hidden style={{ width: `${r.share * 100}%` }} /></li>))}</ul>
      </Panel>
      <Panel title="Weighted score by category" note="Shows which kind of risk the mix leans on.">
        <ul className="space-y-3">{data.categories.map((c) => (
          <li key={c.id} className="text-sm"><div className="mb-1 flex justify-between"><span>{c.name}{c.scored_share < 0.9999 && <span className="text-muted"> · {pct(c.scored_share)} of weight scored</span>}</span><span className="num">{fmt(c.score)}</span></div>
            <div className="h-2.5 rounded-r bg-raised" aria-hidden><div className="h-full rounded-r bg-series-1" style={{ width: `${c.score ?? 0}%` }} /></div></li>))}</ul>
      </Panel>
    </div>
    <Panel title="Detail" className="xl:col-span-2">
      <Scroll label="Countries held"><table className="w-full min-w-2xl text-sm">
        <thead><tr className="border-b border-line"><th className="py-2 pr-4">Country</th><th className="num pr-4">Weight, % of portfolio</th><th className="num pr-4">Share</th>
          <th className="num pr-4">Score</th><th className="pr-4">Band</th><th className="num pr-4">Contribution, points</th><th className="num">Coverage</th></tr></thead>
        <tbody>{data.countries.map((c) => <tr key={c.iso3} className="border-b border-line/60">
          <td className="py-2 pr-4">{c.name}</td><td className="num pr-4">{fmt(c.weight)}</td><td className="num pr-4">{pct(c.share)}</td><td className="num pr-4">{fmt(c.score)}</td>
          <td className="pr-4"><Band band={c.band} /></td><td className="num pr-4">{fmt(c.contribution)}</td><td className="num">{pct(c.coverage)}</td></tr>)}
          <tr className="font-semibold"><td className="py-2 pr-4">Total</td><td className="num pr-4">{fmt(data.total)}</td><td className="num pr-4">100%</td><td /><td /><td className="num pr-4">{fmt(data.score)}</td><td /></tr></tbody>
      </table></Scroll>
    </Panel>
  </>;
}

export default function Portfolio() {
  const h = useHoldings();
  const query = useDebounced(h.query);
  const list = useApi<Overview>("/api/overview");
  const { data, error, retry } = useApi<PortfolioData>(query ? `/api/portfolio?holdings=${query}` : null);
  if (list.error) return <Failure message={list.error} retry={list.retry} />;
  if (!list.data) return <Loading />;
  const countries = [...list.data.countries].sort((a, b) => a.name.localeCompare(b.name));
  const even = String(Math.floor(10000 / countries.length) / 100);
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <div className="xl:col-span-2"><h1 className="text-2xl font-semibold">Portfolio exposure</h1>
        <p className="mt-1 max-w-prose text-sm text-muted">Enter hypothetical weights as a percentage of a whole portfolio. They can add up to less than 100%. They stay on this computer.</p></div>
      <Panel title="Hypothetical weights" className="xl:col-span-2"
        action={<div className="flex flex-wrap gap-2">
          <button className="field cursor-pointer" onClick={() => h.setDraft(Object.fromEntries(countries.map((c) => [c.iso3, even])))}>Equal weights</button>
          <button className="field cursor-pointer disabled:opacity-50" disabled={h.total <= 0 || h.bad.length > 0} onClick={h.scale}>Scale to 100%</button>
          <button className="field cursor-pointer" onClick={() => h.setDraft({})}>Clear</button></div>}>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">{countries.map((c) => (
          <label key={c.iso3} className="text-sm"><span className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-sm" style={{ background: bandColor(c.band) }} />{c.name}</span>
            <span className="mt-1 flex items-center gap-1.5"><input className="field num w-full" inputMode="decimal" placeholder="0" value={h.draft[c.iso3] ?? ""}
              aria-invalid={h.bad.includes(c.iso3)} onChange={(e) => h.setDraft({ ...h.draft, [c.iso3]: e.target.value })} />%</span></label>))}</div>
        <p role="status" className="mt-4 text-sm">
          Total: <strong className="font-semibold">{fmt(h.total, 2)}%</strong>{" "}
          {h.bad.length > 0 ? <span className="text-warn">⚠ Weights must be numbers of zero or more.</span>
            : h.over ? <span className="text-warn">⚠ More than 100%. Lower a weight or scale to 100%.</span>
            : <span className="text-muted">Rest of portfolio, not analysed: {fmt(100 - h.total, 2)}%</span>}</p>
      </Panel>
      {!h.query ? <p className="py-10 text-center text-muted xl:col-span-2">{h.total > 0 || h.bad.length ? "Fix the weights above to see the analysis." : "Enter at least one weight, or start from equal weights."}</p>
        : error ? <div className="xl:col-span-2"><Failure message={error} retry={retry} /></div>
        : !data ? <Loading /> : <><Results data={data} />
          <p className="text-sm xl:col-span-2"><Link className="link" to="/scenarios">See how this mix responds to hypothetical events</Link></p></>}
    </div>
  );
}
