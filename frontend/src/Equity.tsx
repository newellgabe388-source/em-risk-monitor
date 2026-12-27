import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { type EquityAnswer, type EquityData, type Num, type Proxy, type Returns, type ShareMarket, type ShareRisk, type ShareWindow, useApi } from "./api";
import LineChart, { type LineDef } from "./LineChart";
import { Chips, usePicks } from "./picks";
import { day, Failure, fmt, Loading, minus, month, Panel, Scroll, Segments, signed, type Sort, sorted, SortHead, split, Warning } from "./ui";
import { ListSwitch } from "./weights";

/** Beyond one year, a return is an average per year. */
const HORIZONS: Record<string, [string, string?]> = {
  day: ["1 day"], month: ["1 month"], ytd: ["This year"], year: ["12 months"], three: ["3 years", "a year"], five: ["5 years", "a year"],
};
const VIEWS = { performance: "US dollars", local: "Local currency", excess: "Against the benchmark" };

const Ticker = ({ p }: { p: Proxy }) =>
  <a className="link ml-1.5 text-note font-normal" href={p.url} target="_blank" rel="noreferrer" title={`${p.name}${p.index ? `, which follows the ${p.index}` : ""}`}>{p.ticker}</a>;

const Name = ({ m, monthly }: { m: ShareMarket; monthly: boolean }) =>
  <th scope="row" className="pin py-2 pr-3 font-medium whitespace-nowrap text-ink"><Link className="hover:text-accent hover:underline" to={`/country/${m.iso3}`}>{m.name}</Link>{monthly && <Ticker p={m.proxy} />}</th>;

const broad = (data: EquityData) => data.monthly ? `Emerging markets, ${data.classification.short}` : "Emerging markets, Nasdaq";

function Others({ data, columns }: { data: EquityData; columns: number }) {
  return <tr className="border-b border-line"><th scope="rowgroup" colSpan={columns} className="py-2 text-note"><span className="sticky left-0">Also covered, not on the {data.classification.short} emerging list</span></th></tr>;
}

function Performance({ data }: { data: EquityData }) {
  const [view, setView] = useState<keyof typeof VIEWS>("performance");
  const [sort, setSort] = useState<Sort>({ key: "year", descending: true });
  const [listed, others] = split(data.markets).map((rows) => sorted(rows, (m) => m[view]?.[sort.key] ?? null, sort.descending));
  const cells = (r: Returns | null) => data.horizons.map((h) => <td key={h} className={`num px-1.5 ${(r?.[h] ?? 0) < 0 ? "text-worse" : ""}`}>{signed(r?.[h] ?? null)}</td>);
  const line = (m: ShareMarket) => <tr key={m.iso3} className="border-b border-line/60"><Name m={m} monthly={data.monthly} />{cells(m[view])}</tr>;
  const total = (name: string, p: Proxy & { performance: Returns }, strong = false) => <tr key={p.ticker} className={`border-b border-line/60 ${strong ? "font-semibold" : "text-muted"}`}>
    <th scope="row" className={`pin py-2 pr-3 sm:whitespace-nowrap ${strong ? "font-semibold text-ink" : ""}`}>{name}{data.monthly && <Ticker p={p} />}</th>{cells(p.performance)}</tr>;
  return <Panel title="Returns" action={<Segments label="Show returns" value={view} options={Object.entries(VIEWS) as [keyof typeof VIEWS, string][]} change={setView} />}
    note={view === "performance" ? `Percent, in US dollars with dividends, to ${day(data.end)}. Select a heading to sort.`
      : view === "local" ? `Percent, counted in each market's own money, to ${day(data.currency_end)}, the last day with every exchange rate.`
      : `Percentage points above or below ${data.benchmark.name}, in US dollars, to ${day(data.end)}.`}>
    <Scroll label="Returns by market"><table className="w-full min-w-xl text-sm">
      <thead><tr className="border-b border-line text-note"><th className="pin align-top font-semibold text-ink">Market</th>
        {data.horizons.map((h) => <SortHead key={h} name={h} label={HORIZONS[h][0]} caption={HORIZONS[h][1]} sort={sort} change={setSort} align="right" />)}</tr></thead>
      {view === "performance" && <tbody>{total(broad(data), data.benchmark, true)}{data.others.map((p) => total(`Emerging markets, ${p.list}`, p))}</tbody>}
      <tbody>{listed.map(line)}</tbody>
      {others.length > 0 && <tbody><Others data={data} columns={data.horizons.length + 1} />{others.map(line)}</tbody>}
    </table></Scroll>
    {view === "performance" && data.others.length > 0 && <p className="mt-3 max-w-[95ch] text-note text-muted">The two broad funds hold different markets. The largest difference is South Korea: MSCI still counts it as emerging, while FTSE Russell calls it developed.</p>}
  </Panel>;
}

/** What became of 100 dollars, and how far each market stood below its peak. */
function Paths({ data, w }: { data: EquityData; w: ShareWindow }) {
  const picks = usePicks("TWN,CHN,IND,BRA");
  const lines: LineDef[] = [...picks.chosen.flatMap((c) => data.markets.filter((m) => m.iso3 === c).map((m) => ({ key: c, name: m.name, color: picks.color(c) }))),
    { key: "benchmark", name: broad(data), color: "var(--color-ink)" }];
  const rows = (values: Record<string, Num[]>) => w.dates.map((date, k) => ({ date, ...Object.fromEntries(lines.map((l) => [l.key, values[l.key][k]])) }));
  return <Panel title="Performance and falls over time" note={`${w.label}, in US dollars with dividends. Choose up to four markets.`}>
    <Chips picks={picks} markets={data.markets} legend="Choose up to four markets" />
    <div className="mt-6 grid min-w-0 gap-x-10 gap-y-8 lg:grid-cols-2">
      <section className="min-w-0"><h3 className="mb-2 text-sm font-medium">Value of 100 dollars invested on {day(w.start)}</h3>
        <LineChart rows={rows(w.growth)} lines={lines} base={100} digits={0} label="Value of 100 dollars by market" /></section>
      <section className="min-w-0"><h3 className="mb-2 text-sm font-medium">Fall from the highest value so far, %</h3>
        <LineChart rows={rows(w.drawdown)} lines={lines} base={0} label="Fall from the peak by market" /></section>
    </div>
  </Panel>;
}

/** The volatility ranking, with the other risk measures beside it. */
function Risk({ data, w }: { data: EquityData; w: ShareWindow }) {
  const [sort, setSort] = useState<Sort>({ key: "volatility", descending: true });
  const unit = data.monthly ? "month" : "day", all = data.benchmark.risk[w.id];
  const [listed, others] = split(data.markets).map((rows) => sorted(rows, (m) => { const v = m.risk[w.id]?.[sort.key as "volatility"] ?? null; return v != null && sort.key === "drawdown" ? -v : v; }, sort.descending));
  const most = Math.max(...data.markets.map((m) => m.risk[w.id]?.volatility ?? 0));
  const cells = (r: ShareRisk | null | undefined, mark: string) => !r ? <td colSpan={6} className="px-1.5 text-muted">Too short a history for this period</td> : <>
    <td className="w-1/4 min-w-40 px-1.5 print:min-w-24"><span className="flex items-center gap-2.5"><span aria-hidden className="h-2.5 grow"><span className={`block h-full rounded-r ${mark}`} style={{ width: `${((r.volatility ?? 0) / most) * 100}%` }} /></span><span className="tabular-nums">{fmt(r.volatility)}</span></span></td>
    <td className="num px-1.5 py-1.5 leading-tight">{fmt(r.drawdown)}<span className="mt-0.5 block text-xs font-normal whitespace-nowrap text-muted print:whitespace-normal">{month(r.peak)} to {month(r.trough)}{r.recovered ? "" : ", not recovered"}</span></td>
    <td className="num px-1.5">{fmt(r.sharpe, 2)}</td><td className="num px-1.5">{fmt(r.beta, 2)}</td>
    <td className="num px-1.5">{fmt(r.var)}</td><td className="num px-1.5">{fmt(r.cvar)}</td></>;
  const line = (m: ShareMarket) => <tr key={m.iso3} className="border-b border-line/60"><Name m={m} monthly={data.monthly} />{cells(m.risk[w.id], "bg-axis")}</tr>;
  const head = (key: string, label: string, caption: string, align: "left" | "right" = "right") => <SortHead name={key} label={label} caption={caption} sort={sort} change={setSort} align={align} />;
  return <Panel title="Volatility ranking and risk measures" note={`From ${all.n} ${data.monthly ? "monthly" : "daily"} returns in US dollars, ${w.label === "1 year" ? "the last year" : w.label.toLowerCase()}. Select a heading to sort.`}
    action={<Link className="link text-sm" to="/methodology#equity">Formulas and why they matter</Link>}>
    <Scroll label="Risk measures by market"><table className="w-full min-w-4xl text-sm">
      <thead><tr className="border-b border-line text-note"><th className="pin align-top font-semibold text-ink">Market</th>
        {head("volatility", "Volatility", "% a year", "left")}{head("drawdown", "Largest fall", "%, from peak to trough")}{head("sharpe", "Sharpe ratio", "Return above cash per unit of volatility")}
        {head("beta", "Beta", "Move when the benchmark moves 1%")}{head("var", "Value at risk", `% loss in one ${unit}, at ${data.confidence}%`)}{head("cvar", "Conditional value at risk", `Average loss in the worst ${100 - data.confidence}%`)}</tr></thead>
      <tbody><tr className="border-b border-line/60 font-semibold"><th scope="row" className="pin py-2 pr-3 font-semibold text-ink sm:whitespace-nowrap print:whitespace-normal">{broad(data)}{data.monthly && <Ticker p={data.benchmark} />}</th>{cells(all, "bg-ink")}</tr></tbody>
      <tbody>{listed.map(line)}</tbody>
      {others.length > 0 && <tbody><Others data={data} columns={7} />{others.map(line)}</tbody>}
    </table></Scroll>
    <p className="mt-3 max-w-[110ch] text-note text-muted">{all.var == null ? `Value at risk needs at least ${data.minimum} returns, so this period has none.`
      : <>Value at risk is what history shows, not a limit: in {100 - data.confidence}% of all {unit}s the loss was larger. {data.monthly && `Here that is only ${all.tail} of ${all.n} months, so the last two columns are rough.`}</>}
      {!data.monthly && " Beta uses weekly returns, because markets close at different hours."}</p>
  </Panel>;
}

/** Two dots for each market: the return in local money and in dollars. The line between them is what the currency did. */
function Currency({ data }: { data: EquityData }) {
  const [h, setH] = useState("year");
  const rows = sorted(data.markets.filter((m) => m.fx_effect?.[h] != null), (m) => m.fx_effect![h], false);
  const values = rows.flatMap((m) => [m.local![h]!, m.dollar![h]!]), low = Math.min(0, ...values), high = Math.max(0, ...values);
  const at = (v: number) => ((v - low) / (high - low || 1)) * 100;
  return <Panel title="What currencies did to the returns" note={`Return in local money against the same return in US dollars, in percent to ${day(data.currency_end)}.`}
    action={<Segments label="Period" value={h} change={setH} options={["ytd", "year", "three", "five"].map((k) => [k, HORIZONS[k][1] ? `${HORIZONS[k][0]}, ${HORIZONS[k][1]}` : HORIZONS[k][0]])} />}>
    <ul aria-hidden className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-note text-muted">
      <li className="flex items-center gap-1.5"><span className="size-3 rounded-full border-2 border-ink" />Local money</li>
      <li className="flex items-center gap-1.5"><span className="size-3 rounded-full bg-ink" />US dollars</li>
      <li className="flex items-center gap-1.5"><span className="h-1 w-5 rounded bg-up" />The currency took away</li>
      <li className="flex items-center gap-1.5"><span className="h-1 w-5 rounded bg-down" />The currency added</li></ul>
    <Scroll label="Returns in local money and in dollars"><table className="w-full text-sm">
      <thead><tr className="border-b border-line text-note"><th className="pr-3">Market</th><th className="w-1/2"><span className="sr-only">Chart</span></th>
        <th className="num pl-4 max-sm:hidden">Local money</th><th className="num pl-4 max-sm:hidden">US dollars</th><th className="num pl-4">Currency effect, points</th></tr></thead>
      <tbody>{rows.map((m) => { const own = at(m.local![h]!), usd = at(m.dollar![h]!), effect = m.fx_effect![h]!;
        return <tr key={m.iso3} className="border-b border-line/60 last:border-0">
          <th scope="row" className="py-1.5 pr-3 font-medium whitespace-nowrap text-ink">{m.name} <span className="font-normal text-muted">{m.currency}</span></th>
          <td><div aria-hidden className="relative mx-2 h-6"><span className="absolute inset-y-0 w-px bg-axis" style={{ left: `${at(0)}%` }} />
            <span className={`absolute top-1/2 h-1 -translate-y-1/2 ${effect < 0 ? "bg-up" : "bg-down"}`} style={{ left: `${Math.min(own, usd)}%`, width: `${Math.abs(own - usd)}%` }} />
            <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink bg-panel" style={{ left: `${own}%` }} />
            <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-ink ring-2 ring-panel" style={{ left: `${usd}%` }} /></div></td>
          <td className="num pl-4 max-sm:hidden">{signed(m.local![h])}</td><td className="num pl-4 max-sm:hidden">{signed(m.dollar![h])}</td>
          <td className="num pl-4 font-medium">{signed(effect)}</td></tr>; })}</tbody>
    </table></Scroll>
  </Panel>;
}

/** Darker means more alike. The scale has no hue, because colour stands for risk on every other page. */
const shade = (v: number) => `color-mix(in srgb, var(--color-ink) ${Math.round(Math.max(v, 0) * 36)}%, var(--color-panel))`;

function Correlations({ data, w }: { data: EquityData; w: ShareWindow }) {
  const { codes, matrix, average, n } = w.correlation, names = new Map(data.markets.map((m) => [m.iso3, m.name]));
  return <Panel title="Do these markets move together?" note={<>Correlation of {data.monthly ? "monthly" : "weekly"} returns in US dollars, {n} {data.monthly ? "months" : "weeks"}. 1 means always together, 0 no link. The average of two emerging markets is <strong className="font-semibold text-ink">{fmt(average, 2)}</strong>.</>}
    action={<p aria-hidden className="flex items-center gap-2 text-note text-muted">0<span className="h-3 w-24 rounded-[3px] border border-line" style={{ background: `linear-gradient(to right, ${shade(0)}, ${shade(1)})` }} />1</p>}>
    <Scroll label="Correlation of share markets"><table className="w-full min-w-[46rem] table-fixed text-center text-note">
      <thead><tr><th className="pin w-26"><span className="sr-only">Market</span></th>{codes.map((c) => <th key={c} scope="col" className="px-0.5 text-center text-xs leading-tight">{names.get(c)}</th>)}</tr></thead>
      <tbody>{codes.map((a, i) => <tr key={a}><th scope="row" className="pin pr-2 text-ink">{names.get(a)}</th>
        {codes.map((b, k) => { const v = matrix[i][k]; return <td key={b} title={`${names.get(a)} and ${names.get(b)}`} className="h-9 border-2 border-panel tabular-nums"
          style={i === k || v == null ? undefined : { background: shade(v) }}>{i === k ? <span className="text-muted">–</span> : fmt(v, 2)}</td>; })}</tr>)}</tbody>
    </table></Scroll>
  </Panel>;
}

function Rolling({ data }: { data: EquityData }) {
  const { rolling: r, markets } = data, [chosen, choose] = useState(["TWN", "CHN"]);
  const [a, b] = chosen.map((c, k) => markets.find((m) => m.iso3 === c) ?? markets[k]);
  const pair = r.pairs[`${a.iso3}-${b.iso3}`] ?? r.pairs[`${b.iso3}-${a.iso3}`];
  const pick = (k: number, other: ShareMarket) => <select className="field" aria-label={k ? "Second market" : "First market"} value={(k ? b : a).iso3} onChange={(e) => choose(k ? [a.iso3, e.target.value] : [e.target.value, b.iso3])}>
    {markets.filter((m) => m !== other).map((m) => <option key={m.iso3} value={m.iso3}>{m.name}</option>)}</select>;
  return <Panel title="How the correlation changes" note={`Each point covers the ${r.size} ${r.unit} before it. When the lines rise, spreading money across markets protects less.`}
    action={<div className="flex flex-wrap items-center gap-2 text-sm text-muted">{pick(0, b)}and{pick(1, a)}</div>}>
    <LineChart label="Rolling correlation" digits={2} base={0} rows={r.dates.map((date, k) => ({ date, average: r.average[k], pair: pair?.[k] }))}
      lines={[{ key: "average", name: "Average of all pairs of emerging markets", color: "var(--color-ink)" }, { key: "pair", name: `${a.name} and ${b.name}`, color: "var(--color-series-1)" }]} />
  </Panel>;
}

function Basis({ data }: { data: EquityData }) {
  const item = (title: string, text: ReactNode) => <div><dt className="font-medium">{title}</dt><dd className="mt-0.5 text-muted">{text}</dd></div>;
  return <Panel title="What these numbers are" id="basis">
    <dl className="grid gap-x-12 gap-y-5 text-sm md:grid-cols-2">{data.monthly ? <>
      {item("A fund stands in for each market", "Every country is represented by a US fund that follows one index of its shares. Such funds report the total return of every month to the US Securities and Exchange Commission. Dividends are reinvested and the fund's costs are already taken off, so a figure is a little below its index.")}
      {item("The numbers arrive late", `A report becomes public one to four months after the month it describes. The newest month that every fund has reported is ${month(data.end)}.`)}
      {item("The benchmark is a stand-in too", `${data.benchmark.name} follows the ${data.benchmark.index}. CalPERS measures its public equity against a customised FTSE index that is not published. The country funds follow MSCI's country indexes, which have the longest public record.`)}
      {data.limited && item("The largest companies count for less", data.limited)}
    </> : <>
      {item("Indexes, not investments", "Nasdaq calculates one total return index for each market, in US dollars with dividends reinvested. An index has no costs, so nobody earns exactly this.")}
      {item("Live, and for personal use", "Fetched directly from FRED® with your own key and never stored. The indexes are Nasdaq's copyright. They never appear on a public copy of this dashboard, and publishing a picture of them needs Nasdaq's permission. The monthly view is free to publish.")}
      {item("The benchmark is a stand-in", `${data.benchmark.name} is neither FTSE's nor MSCI's index, and CalPERS uses a customised FTSE one that is not published. ${data.missing.length ? `Nasdaq has no index here for ${data.missing.join(" and ")}, which only the monthly view covers.` : ""}`)}
    </>}
      {item("Local money", "Worked out from the daily exchange rates of the BIS. For China the yuan is used throughout, although many of its shares trade in Hong Kong or US dollars.")}</dl>
    <details className="mt-5"><summary className="link inline text-sm">Show what stands for each market</summary>
      <Scroll label="What stands for each market"><table className="mt-3 w-full min-w-xl text-sm"><thead><tr className="border-b border-line text-note"><th className="pr-4">Market</th><th className="pr-4">{data.monthly ? "Fund" : "Index"}</th>{data.monthly && <th>Index it follows</th>}</tr></thead>
        <tbody>{[{ name: broad(data), proxy: data.benchmark as Proxy }, ...data.others.map((p) => ({ name: `Emerging markets, ${p.list}`, proxy: p as Proxy })), ...data.markets].map(({ name, proxy: p }) => <tr key={name} className="border-b border-line/60 last:border-0">
          <th scope="row" className="py-1.5 pr-4 font-medium text-ink">{name}</th><td className="pr-4"><a className="link" href={p.url} target="_blank" rel="noreferrer">{p.name}</a> ({p.ticker})</td>{data.monthly && <td>{p.index}</td>}</tr>)}</tbody></table></Scroll></details>
  </Panel>;
}

function Report({ data, source }: { data: EquityData; source?: ReactNode }) {
  const [span, setSpan] = useState("five");
  const w = data.windows.find((x) => x.id === span) ?? data.windows[data.windows.length - 1];
  return <div className="grid grid-cols-1 gap-7">
    <div><h1 className="page-title">Equity markets</h1>
      <p className="lead mt-2"><strong className="font-semibold text-ink">{data.text.title}.</strong> {minus(data.text.text)}</p>
      <p className="mt-2 text-sm text-muted">Separate from the country risk score: nothing on this page changes a score.</p>
      <div className="mt-5 flex flex-wrap items-center gap-3">{source}
        <Segments label="Period for the charts and risk measures" value={w.id} change={setSpan} options={data.windows.map((x) => [x.id, x.label])} />
        <ListSwitch value={data.classification.id} options={data.classification.options} /></div></div>
    {data.errors.length > 0 && <div role="alert" className="space-y-1">{data.errors.map((e) => <Warning key={e}>{e}</Warning>)}</div>}
    <Performance data={data} />
    <Paths data={data} w={w} />
    <Risk data={data} w={w} />
    <Currency data={data} />
    <Correlations data={data} w={w} />
    <Rolling data={data} />
    <Basis data={data} />
  </div>;
}

/** Daily indexes if this server has a FRED key, otherwise the monthly fund returns that it stores. */
export default function Equity() {
  const daily = useApi<EquityAnswer>("/api/equity/daily"), monthly = useApi<EquityAnswer>("/api/equity");
  const [source, setSource] = useState("daily");
  const live = daily.data?.state === "ok", failed = daily.error ?? (daily.data?.state === "failed" ? daily.data.errors.join(". ") : null);
  if (!daily.data && !daily.error) return <Loading />;
  if (monthly.error && !live) return <Failure message={monthly.error} retry={monthly.retry} />;
  const data = live && source === "daily" ? daily.data : monthly.data;
  if (!data) return <Loading />;
  if (data.state !== "ok") return <Failure message="No data yet. The fund reports are part of the next download." retry={monthly.retry} />;
  return <>
    {failed && <div role="alert" className="mb-5"><Warning>The daily indexes could not be fetched, so this page shows monthly fund returns. {failed}. <button type="button" className="link cursor-pointer" onClick={daily.retry}>Try again</button></Warning></div>}
    <Report data={data} source={live && <Segments label="Source" value={source} change={setSource} options={[["daily", "Daily indexes"], ["monthly", "Monthly fund returns"]]} />} />
  </>;
}
