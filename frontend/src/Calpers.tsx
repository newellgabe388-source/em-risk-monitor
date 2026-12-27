import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { Disclosed, Num, Part } from "./api";
import { money } from "./holdings";
import { day, fmt, Panel, Scroll, signed, Stat } from "./ui";

const millions = (v: number) => (v < 0.5 ? "0" : Math.round(v).toLocaleString("en-US"));
const External = ({ href, children }: { href: string; children: ReactNode }) => <a className="link" href={href} target="_blank" rel="noreferrer">{children}</a>;

export function SourcesOfRisk({ data }: { data: Disclosed }) {
  return <Panel title="Main sources of risk" note="What could hurt these shares most, each measured in its own way. The panels below show the detail.">
    <div className="grid gap-x-10 gap-y-6 sm:grid-cols-2 lg:grid-cols-3">{data.sources_of_risk.map((r) =>
      <Stat key={r.label} label={r.label} note={r.text}>{r.value}</Stat>)}</div>
  </Panel>;
}

/** Columns that a table only shows if its own panel has the room. */
const WIDE = "hidden @min-[44rem]:table-cell", MIDDLE = "hidden @min-[29rem]:table-cell";
const Table = ({ label, children }: { label: string; children: ReactNode }) => <div className="@container"><Scroll label={label}><table className="w-full text-sm">{children}</table></Scroll></div>;

/** A bar for CalPERS and a mark for the index fund on the same scale. */
function Versus({ rows, head, name }: { rows: Part[]; head: string; name: (r: Part) => ReactNode }) {
  const max = Math.max(...rows.flatMap((r) => [r.share, r.fund ?? 0]));
  return <Table label={`CalPERS and the index fund, by ${head.toLowerCase()}`}>
    <thead><tr className="border-b border-line text-note"><th className="pr-3">{head}</th><th className={`num pr-4 ${WIDE}`}>US$ million</th><th className="w-1/4 @min-[44rem]:w-2/5"><span className="sr-only">Chart</span></th>
      <th className="num pl-3">CalPERS</th><th className={`num pl-3 ${MIDDLE}`}>Index fund</th><th className="num pl-3">Difference</th></tr></thead>
    <tbody>{rows.map((r) => <tr key={r.name} className="border-b border-line/60 last:border-0">
      <th scope="row" className="py-2 pr-3 font-medium text-ink">{name(r)}</th><td className={`num pr-4 ${WIDE}`}>{millions(r.value)}</td>
      <td><div aria-hidden className="relative h-4"><span className="absolute inset-y-0.5 left-0 rounded-r bg-series-1" style={{ width: `${(r.share / max) * 100}%` }} />
        {r.fund != null && <span className="absolute inset-y-0 w-[3px] -translate-x-1/2 bg-ink ring-1 ring-panel" style={{ left: `${(r.fund / max) * 100}%` }} />}</div></td>
      <td className="num pl-3">{fmt(r.share)}%</td><td className={`num pl-3 ${MIDDLE}`}>{r.fund == null ? "–" : `${fmt(r.fund)}%`}</td>
      <td className="num pl-3 font-medium">{r.fund == null ? "–" : signed(r.share - r.fund)}</td></tr>)}</tbody>
  </Table>;
}

const Key = () => <ul aria-hidden className="flex flex-wrap gap-x-5 gap-y-1 text-note text-muted">
  <li className="flex items-center gap-1.5"><span className="h-3 w-4 rounded-r bg-series-1" />CalPERS</li>
  <li className="flex items-center gap-1.5"><span className="h-3.5 w-[3px] bg-ink" />Index fund</li></ul>;

export function Countries({ data }: { data: Disclosed }) {
  const { fund } = data, others = data.countries.find((c) => c.name === "other");
  return <Panel title="Countries against the index fund" action={<Key />}
    note={<>Share of the emerging market shares, in percent. The index fund is the <External href={fund.url}>{fund.name}</External> on {day(fund.date)}, a month after CalPERS' list. The difference is in percentage points.</>}>
    <Versus rows={data.countries} head="Market" name={(r) => { const c = r as Disclosed["countries"][number];
      return c.name === "other" ? `${c.names.length} others` : c.covered ? <Link className="hover:text-accent hover:underline" to={`/country/${c.name}`}>{c.label}</Link> : c.label; }} />
    {others && <p className="mt-3 max-w-[100ch] text-note text-muted">The others are markets with less than 0.5% of CalPERS' shares: {others.names.slice(0, 11).join(", ")}{others.names.length > 11 && ` and ${others.names.length - 11} more`}.</p>}
  </Panel>;
}

export function Industries({ data }: { data: Disclosed }) {
  const unknown = data.sectors.find((s) => !s.name)?.fund;
  return <Panel title="Industries against the index fund" action={<Key />} note={`From fund reports, in groups of this project's own.${unknown ? ` ${fmt(unknown, 0)}% of the fund has no industry, so its other parts are a little too low.` : ""}`}>
    <Versus rows={data.sectors} head="Industry" name={(r) => r.name || <span className="font-normal text-muted">No industry found</span>} />
  </Panel>;
}

export function Largest({ data }: { data: Disclosed }) {
  return <Panel title="Largest holdings" action={<a className="field print:hidden" href="/api/calpers/holdings.csv">Download all as CSV</a>}
    note={`${data.securities.toLocaleString("en-US")} securities of ${data.companies.toLocaleString("en-US")} companies. The ten largest make up ${fmt(data.top, 0)}%, and the whole is as concentrated as ${fmt(data.effective, 0)} equal holdings.`}>
    <Table label="Largest holdings">
      <thead><tr className="border-b border-line text-note"><th className="pr-3">Company</th><th className={`pr-3 ${MIDDLE}`}>Market</th><th className={`pr-3 ${WIDE}`}>Industry</th>
        <th className="num pr-3">US$ million</th><th className="num pl-3">CalPERS</th><th className={`num pl-3 ${MIDDLE}`}>Index fund</th></tr></thead>
      <tbody>{data.largest.map((r) => <tr key={r.name} className="border-b border-line/60 last:border-0">
        <th scope="row" className="py-2 pr-3 font-medium text-ink">{r.name}</th><td className={`pr-3 whitespace-nowrap ${MIDDLE}`}>{r.country}</td><td className={`pr-3 text-muted ${WIDE}`}>{r.sector || "Not found"}</td>
        <td className="num pr-3">{millions(r.value)}</td><td className="num pl-3 font-medium">{fmt(r.share)}%</td><td className={`num pl-3 ${MIDDLE}`}>{r.fund == null ? "–" : `${fmt(r.fund)}%`}</td></tr>)}</tbody>
    </Table>
  </Panel>;
}

export function Currencies({ data }: { data: Disclosed }) {
  const { currencies: c } = data;
  const cells = (r: { shares: number; forwards: number; net: number }) => <><td className="num pr-3">{millions(r.shares)}</td>
    <td className="num pr-3">{Math.abs(r.forwards) < 0.5 ? "0" : fmt(r.forwards, 0)}</td><td className="num">{millions(r.net)}</td></>;
  return <Panel title={`Shares by currency on ${day(c.as_of)}`} note={<>In US$ million, for all funds that CalPERS manages. Newer than the list of securities, but without company names. A negative forward contract is a sale of the currency, which reduces the risk.</>}>
    <Scroll label="Shares and forward contracts by currency"><table className="w-full text-sm">
      <thead><tr className="border-b border-line text-note"><th className="pr-3">Currency</th><th className="num pr-3">Shares</th><th className="num pr-3">Forward contracts</th><th className="num">Exposure</th></tr></thead>
      <tbody>{c.rows.map((r) => <tr key={r.names[0]} className="border-b border-line/60">
        <th scope="row" className="py-1.5 pr-3 font-medium text-ink">{r.names.length > 1 ? `${r.names.length} others` : <>{r.names[0]} <span className="font-normal text-muted">{r.names[0] === "HKD" ? "Hong Kong" : r.places[0]}</span></>}</th>{cells(r)}</tr>)}</tbody>
      <tfoot><tr className="font-semibold *:pt-2"><th scope="row" className="pr-3 font-semibold text-ink">All of these</th>{cells(c.total)}</tr></tfoot>
    </table></Scroll>
    <p className="mt-3 text-note text-muted">Source: <External href={c.url}>{c.title}</External>, page {c.page}. {c.note}</p>
  </Panel>;
}

/** The only figures CalPERS publishes about its emerging market portfolios, and the evidence that a FTSE fund is the right stand-in. */
export function Portfolios({ data }: { data: Disclosed }) {
  const { portfolios: p } = data;
  const rates = (r: { one: Num; three: Num; five: Num; ten: Num }) => (["one", "three", "five", "ten"] as const).map((k) => <td key={k} className="num pl-3">{r[k] == null ? "–" : fmt(r[k])}</td>);
  const row = (name: ReactNode, r: Parameters<typeof rates>[0], value: Num, strong = false) => <>
    <th scope="row" className={`py-2 pr-3 text-ink ${strong ? "font-semibold" : "font-medium"}`}>{name}</th><td className="num pr-3">{value == null ? "" : millions(value)}</td>{rates(r)}</>;
  return <Panel title="The four dedicated emerging market portfolios" note={<>{money(p.total, false)} on {day(p.as_of)}. CalPERS publishes the size and the return of each, but not what it holds or in which countries. So nothing here is split by country.</>}>
    <Scroll label="Emerging market portfolios"><table className="w-full min-w-xl text-sm">
      <thead><tr className="border-b border-line text-note"><th className="pr-3">Portfolio</th><th className="num pr-3">US$ million</th><th className="num pl-3">1 year, %</th><th className="num pl-3">3 years, % a year</th><th className="num pl-3">5 years, % a year</th><th className="num pl-3">10 years, % a year</th></tr></thead>
      <tbody>{p.rows.map((r) => <tr key={r.name} className="border-b border-line/60">{row(r.name, r, r.value)}</tr>)}
        <tr className="border-b border-line">{row("CalPERS' emerging market benchmark", p.benchmark, null, true)}</tr></tbody>
      {p.funds.length > 0 && <tbody><tr><th scope="rowgroup" colSpan={6} className="pt-4 pb-1 text-note">Which index fund comes closest to that benchmark?</th></tr>
        {p.funds.map((r) => <tr key={r.ticker} className="border-b border-line/60 last:border-0">{row(<>{r.list} fund <span className="font-normal text-muted">{r.ticker}</span></>, r, null)}</tr>)}</tbody>}
    </table></Scroll>
    <p className="mt-3 max-w-[100ch] text-note text-muted">Source: <External href={p.url}>{p.title}</External>, page {p.page}. A dash means that no figure was published, usually because the portfolio is younger.
      {p.funds.length > 0 && ` ${p.note} Fund returns are after the fund's costs and cover seven years at most.`}</p>
  </Panel>;
}

const HOW: Record<string, string> = { "price and name": "Same price on the day and same name", "name": "Same name only", "by hand": "Decided by hand, with a reason", "no country": "Matched, but to no single country", "not matched": "Not matched" };

export function Matching({ data }: { data: Disclosed }) {
  return <Panel title="How each security got its country" note={`The whole list: ${data.list.securities.toLocaleString("en-US")} international securities worth ${money(data.list.value, false)}. It adds up to the total that CalPERS prints.`}>
    <Scroll label="How the securities were matched"><table className="w-full text-sm">
      <thead><tr className="border-b border-line text-note"><th className="pr-3">Matched by</th><th className="num pr-3">Securities</th><th className="num pr-3">US$ million</th><th className="num">Of the value</th></tr></thead>
      <tbody>{data.quality.map((q) => <tr key={q.how} className="border-b border-line/60 last:border-0"><th scope="row" className="py-2 pr-3 font-medium text-ink">{HOW[q.how] ?? q.how}</th>
        <td className="num pr-3">{q.securities.toLocaleString("en-US")}</td><td className="num pr-3">{millions(q.value)}</td><td className="num">{fmt(q.share)}%</td></tr>)}</tbody>
    </table></Scroll>
  </Panel>;
}
