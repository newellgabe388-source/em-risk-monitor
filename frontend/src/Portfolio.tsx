import { ArrowRight } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { type Disclosed, type Effect, type Market, type Num, type Overview, type PortfolioData, useApi } from "./api";
import { Countries, Currencies, Industries, Largest, Matching, Portfolios, SourcesOfRisk } from "./Calpers";
import { BasisLine, BasisList, FundSize, Modes, money, useDebounced, useHoldings, WORDS } from "./holdings";
import { Band, day, Failure, fmt, FxNote, Loading, Panel, pct, Scale, Score, Scroll, Segments, signed, Stat, useLevel, Warning } from "./ui";

const points = (v: Num) => (v == null ? "–" : `${signed(v, 2)} bp`);

function Inputs({ markets }: { markets: Market[] }) {
  const h = useHoldings();
  const rows = [...markets].sort((a, b) => a.name.localeCompare(b.name));
  // The same split as the "Equal split" figure beside the results: the markets on the chosen emerging list.
  const emerging = rows.filter((c) => c.included), even = String(Math.floor(10000 / emerging.length) / 100);
  return <Panel title={h.example ? "Example mix" : "Your mix"} className="lg:sticky lg:top-4"
    note={h.example ? "1% of a $100 billion fund in each emerging market. Change any number to use your own." : "Percent of the whole fund held in each market."}>
    <div className="grid gap-x-8 sm:grid-cols-2 lg:grid-cols-1">{rows.map((c) => (
      <label key={c.iso3} className="flex items-center justify-between gap-2 border-b border-line/60 py-1.5 text-sm"><span className="truncate">{c.name}{!c.included && <span className="text-muted"> ({c.class_name.toLowerCase()})</span>}</span>
        <span className="flex items-center gap-1.5 text-muted"><input className="field num w-16 px-2! py-1!" inputMode="decimal" placeholder="0" value={h.draft[c.iso3] ?? ""}
          aria-invalid={h.bad.includes(c.iso3)} onChange={(e) => h.setDraft({ ...h.draft, [c.iso3]: e.target.value })} />%</span></label>))}</div>
    <div role="status" className="my-4 text-sm">
      <p className="flex justify-between"><span>Total</span><strong className="font-semibold tabular-nums">{fmt(h.total, 2)}%</strong></p>
      {h.bad.length > 0 ? <Warning>Weights must be numbers of zero or more.</Warning>
        : h.over ? <Warning>More than 100%. Lower a weight or scale to 100%.</Warning>
        : <p className="flex justify-between text-muted"><span>Rest of the fund, not analysed</span><span className="tabular-nums">{fmt(100 - h.total, 2)}%</span></p>}
    </div>
    <FundSize />
    <div className="mt-5 flex flex-wrap gap-2">
      <button type="button" className="field" onClick={() => h.setDraft(Object.fromEntries(emerging.map((c) => [c.iso3, even])))}>Split equally</button>
      <button type="button" className="field disabled:opacity-50" disabled={h.total <= 0 || h.bad.length > 0} onClick={h.scale}>Scale to 100%</button>
      {!h.example && <button type="button" className="field" onClick={h.useExample}>Use the example</button>}
      <button type="button" className="field" onClick={h.clear}>Clear</button>
    </div>
    <p className="mt-4 text-note text-muted">Saved in this browser only. The numbers are sent to this app's server to work out the results and are not kept there. Do not enter confidential holdings.</p>
  </Panel>;
}

/** Two bars per market: its part of the money, and its part of the risk, counted by score or by volatility. */
function Shares({ data }: { data: PortfolioData }) {
  const [view, setView] = useState<"score" | "volatility">("score");
  const swings = view === "volatility" && !!data.volatility, covered = swings ? data.volatility!.covered : data.scored_share;
  const rows = data.countries.map((c) => ({ ...c, money: swings ? c.volatility_money : c.score_money, risk: swings ? c.volatility_share : c.risk_share }));
  const max = Math.max(...rows.flatMap((c) => [c.money ?? 0, c.risk ?? 0])), { others: o } = data;
  return <Panel title="Where the risk comes from" note="A market whose lower bar is the longer one brings more risk than its size suggests."
    action={data.volatility && <Segments label="Count risk by" value={view} change={setView} options={[["score", "Risk score"], ["volatility", "Volatility"]]} />}>
    <ul aria-hidden className="mb-2 flex flex-wrap gap-x-5 gap-y-1 text-note text-muted">
      <li className="flex items-center gap-1.5"><span className="size-3 rounded-[3px] bg-axis" />Share of the money</li>
      <li className="flex items-center gap-1.5"><span className="size-3 rounded-[3px] bg-ink" />Share of the {swings ? "volatility" : "risk score"}</li>
    </ul>
    <Scroll label="Countries held"><table className="w-full text-sm sm:min-w-xl">
      <thead><tr className="border-b border-line text-note"><th className="pr-3">Market</th><th className="pr-3 text-center">{swings ? "Volatility, % a year" : "Score"}</th><th className="num pr-3 max-sm:hidden">{WORDS[data.mode].of}</th>
        <th className="w-2/5"><span className="sr-only">Chart</span></th><th className="num pr-3 max-sm:hidden">Of the money</th><th className="num">Of the risk</th></tr></thead>
      <tbody>{rows.map((c) => <tr key={c.iso3} className="border-b border-line/60 last:border-0">
        <th scope="row" className="py-2 pr-3 font-medium text-ink"><Link className="hover:text-accent hover:underline" to={`/country/${c.iso3}`}>{c.name}</Link></th>
        <td className="pr-3 text-center">{swings ? <span className="tabular-nums">{fmt(c.volatility)}</span> : <Score value={c.score} />}</td><td className="num pr-3 max-sm:hidden">{fmt(c.weight, 2)}%</td>
        <td className="pr-4"><div aria-hidden className="space-y-0.5"><div className="h-2 rounded-r bg-axis" style={{ width: `${((c.money ?? 0) / max) * 100}%` }} />
          <div className="h-2 rounded-r bg-ink" style={{ width: `${((c.risk ?? 0) / max) * 100}%` }} /></div></td>
        <td className="num pr-3 max-sm:hidden">{c.money == null ? "–" : pct(c.money)}</td><td className="num">{c.risk == null ? swings ? "No data" : "No score" : pct(c.risk)}</td></tr>)}</tbody>
    </table></Scroll>
    {(o || covered < 0.9999) && <p className="mt-3 max-w-[100ch] text-note text-muted">Both bars show shares of the {pct(covered)} of the holdings that {swings ? "have a fund with a full history" : "have a score"}.
      {o && ` The other ${fmt(o.share * 100)}% are in ${o.names.length} market${o.names.length === 1 ? "" : "s"} that this dashboard does not cover (${o.names.slice(0, 5).join(", ")}${o.names.length > 5 ? " …" : ""})${o.unplaced ? " or have no known country" : ""}.`}</p>}
  </Panel>;
}

const Small = ({ label, value, children }: { label: string; value: string; children: ReactNode }) => <div className="text-sm">
  <dt className="text-muted">{label}</dt><dd><strong className="font-semibold tabular-nums">{value}</strong><span className="mt-0.5 block text-note text-muted">{children}</span></dd></div>;

/** What the split by country would have done in the last five years. */
function Volatility({ data }: { data: PortfolioData }) {
  const { volatility: v, mode } = data;
  if (!v) return <Panel title="Past volatility"><p className="text-sm text-muted">There are no fund returns for these markets yet. They are part of the next download.</p></Panel>;
  const loss = (x: Effect & { loss: number }) => (x.usd_m == null ? `${fmt(x.loss)}%` : money(-x.usd_m, false));
  const part = (x: Effect & { loss: number }) => (x.usd_m == null ? "" : `${fmt(x.loss)}% of the value. `);
  return <Panel title="Past volatility" action={<Link className="link text-sm" to="/methodology#portfolio">Formulas and why they matter</Link>}
    note={<>What this split by country would have done in the {v.months} months to {day(v.end)}, in US dollars, with a fund standing in for each market's shares{v.covered < 0.9999 && `. It covers ${pct(v.covered)} of the holdings`}. The past is not a forecast.</>}>
    <div className="grid gap-6 sm:grid-cols-3">
      <Stat label="Volatility, per year" note={<>{mode === "benchmark" ? "The fund itself, whose weights changed in that time" : v.benchmark_name}: {fmt(v.benchmark)}%</>}>{fmt(v.value)}%</Stat>
      <Stat label="Value at risk, one month" note={`${part(v.var)}The loss was larger in 5% of the months.`}>{loss(v.var)}</Stat>
      <Stat label="Average loss in those worst months" note={`${part(v.cvar)}Only ${v.cvar.months} months, so this is rough.`}>{loss(v.cvar)}</Stat>
    </div>
    <dl className={`mt-6 grid gap-x-8 gap-y-4 border-t border-line pt-5 sm:grid-cols-2 ${v.tracking == null ? "lg:grid-cols-3" : "lg:grid-cols-4"}`}>
      <Small label="If all markets had moved together" value={`${fmt(v.undiversified)}% a year`}>The gap to the figure above is what spreading the money achieved.</Small>
      <Small label="In local money" value={v.local == null ? "Not available" : `${fmt(v.local)}% a year`}>{v.local == null ? "A currency has no rate for part of this time." : "Without the changes in exchange rates."}</Small>
      <Small label="Beta to the index fund" value={fmt(v.beta, 2)}>The average move when the fund moved 1%.</Small>
      {v.tracking != null && <Small label="Tracking error to the index fund" value={`${fmt(v.tracking)}% a year`}>From different country weights alone.{mode === "calpers" && " Holding other companies adds to it."}</Small>}
    </dl>
  </Panel>;
}

function CurrencyEffect({ data }: { data: PortfolioData }) {
  const { fx } = data;
  const missing = [...data.countries.filter((c) => c.fx_move == null).map((c) => c.currency), ...(data.others ? ["the markets not covered here"] : [])]
    .reduce((text, name, k, all) => text + (k === 0 ? "" : k === all.length - 1 ? " or " : ", ") + name, "");
  return <Panel title={`Currency effect on ${data.whole}`} note="What exchange rates did to its value in five trading days, if nothing was hedged and local prices stood still.">
    {fx.bps == null ? <Warning>{fx.stale ? "The last daily rates are more than five days old, so no effect is shown." : "None of these currencies has a rate on both dates."}</Warning> : <>
      <div className="grid gap-6 sm:grid-cols-3">
        <Stat label="In dollars" note={fx.usd_m == null ? "Enter a fund size to see dollars" : `${day(fx.start)} to ${day(fx.end)}`}>{money(fx.usd_m)}</Stat>
        <Stat label="In basis points" note={`1 bp is 0.01% of ${data.whole}`}>{points(fx.bps)}</Stat>
        <Stat label="Holdings covered" note={missing ? <span className="text-warn">No rate for {missing}</span> : "Every currency has a rate"}>{pct(fx.covered_share)}</Stat>
      </div>
      <details className="mt-4"><summary className="link inline text-sm">Show each currency</summary>
        <Scroll label="Currency contributions"><table className="mt-3 w-full min-w-lg text-sm">
          <thead><tr className="border-b border-line text-note"><th>Currency</th><th className="num">{WORDS[data.mode].of}</th><th className="num">Against the dollar</th><th className="num">Basis points</th><th className="num">In dollars</th></tr></thead>
          <tbody>{data.countries.map((c) => <tr key={c.iso3} className="border-b border-line/60 last:border-0">
            <th scope="row" className="py-2 font-medium text-ink">{c.currency}</th><td className="num">{fmt(c.weight, 2)}%</td><td className="num">{c.fx_move == null ? "No rate" : `${signed(c.fx_move, 2)}%`}</td>
            <td className="num">{points(c.fx_effect.bps)}</td><td className="num">{money(c.fx_effect.usd_m)}</td></tr>)}</tbody>
        </table></Scroll></details>
    </>}
    <p className="mt-4 text-note text-muted"><FxNote fx={fx} /> Weights are those at the start.</p>
  </Panel>;
}

function Results({ data }: { data: PortfolioData }) {
  const level = useLevel();
  const bar = "h-2.5 rounded-r", { it } = WORDS[data.mode];
  return <>
    <section aria-label="Summary" className="surface p-5 sm:p-6">
      <div className="mb-4 grid grid-cols-2 gap-6 sm:grid-cols-3">
        <Stat label={`Risk score of ${it}`} note={<Band band={data.band} />}>{fmt(data.score)}</Stat>
        <Stat label="Equal split" note="The emerging markets, in equal parts">{fmt(data.equal_weight_score)}</Stat>
        <Stat label="Three largest markets" note={`${data.held} held, spread like ${fmt(data.effective_countries)} equal holdings (HHI ${fmt(data.hhi, 2)})`}>{pct(data.top3_share)}</Stat>
      </div>
      <Scale score={data.score} range={data.bounds} label={`Risk score of ${it}`} />
      <p className="mt-3 max-w-[100ch] text-note text-muted">The score is the average of the market scores, weighted by size. It is not volatility or an expected loss, and it gives no credit for spreading risk.
        {data.bounds[0] != null && ` The grey band shows what missing data allows: ${fmt(data.bounds[0], 0)} to ${fmt(data.bounds[1], 0)}.`}</p>
    </section>
    <Shares data={data} />
    <Volatility data={data} />
    <CurrencyEffect data={data} />
    <div className="grid min-w-0 gap-7 md:grid-cols-2">
      <Panel title="Risk factors" note="Each factor's score, weighted by size.">
        <ul className="space-y-3">{data.categories.map((c) => (
          <li key={c.id} className={`${level(c.score)} text-sm`}><div className="mb-1 flex justify-between"><span>{c.name}{c.scored_share < data.scored_share - 0.0001 && <span className="text-muted"> ({pct(c.scored_share)} scored)</span>}</span><span className="font-medium tabular-nums">{fmt(c.score, 0)}</span></div>
            <div className={`${bar} bg-raised`} aria-hidden><div className={`${bar} bg-(--mark)`} style={{ width: `${c.score ?? 0}%` }} /></div></li>))}</ul>
      </Panel>
      <Panel title="Regions" note="Share of the holdings.">
        <ul className="space-y-3">{data.regions.map((r) => (
          <li key={r.region} className="text-sm"><div className="mb-1 flex justify-between"><span>{r.region}</span><span className="font-medium tabular-nums">{pct(r.share)}</span></div>
            <div className={`${bar} bg-axis`} aria-hidden style={{ width: `${r.share * 100}%` }} /></li>))}</ul>
      </Panel>
    </div>
  </>;
}

const Stack = ({ children }: { children: ReactNode }) => <div className="grid min-w-0 grid-cols-1 content-start gap-7">{children}</div>;
const About = ({ data }: { data: PortfolioData }) => <Panel title="What these numbers are" id="basis"><BasisList basis={data.basis} /></Panel>;

/** CalPERS' own list first, then the results that every mode has, then what CalPERS published for other dates. */
const Research = ({ data, held }: { data: PortfolioData; held: Disclosed }) => <Stack>
  <SourcesOfRisk data={held} /><Countries data={held} />
  <div className="grid min-w-0 grid-cols-1 gap-7 lg:grid-cols-2"><Industries data={held} /><Largest data={held} /></div>
  <Results data={data} /><Currencies data={held} /><Portfolios data={held} /><About data={data} /><Matching data={held} />
</Stack>;

const EMPTY = "Enter how a fund is split across these markets to see its risk score, currency effect and stress tests.";

export default function Portfolio() {
  const { mode, request, total, bad } = useHoldings();
  const body = useDebounced(request());
  const list = useApi<Overview>("/api/overview");
  const { data: found, error, retry } = useApi<PortfolioData>(body && "/api/portfolio", body);
  const research = useApi<Disclosed>(mode === "calpers" ? "/api/calpers" : null);
  // Results of the mode chosen before must not show under the new one's name.
  const data = found?.mode === mode ? found : undefined, held = mode === "calpers" ? research.data : undefined;
  if (list.error) return <Failure message={list.error} retry={list.retry} />;
  if (!list.data) return <Loading />;
  const failed = error ? <Failure message={error} retry={retry} /> : mode === "calpers" && research.error ? <Failure message={research.error} retry={research.retry} /> : null;
  const ready = body && data && (mode !== "calpers" || held);
  return <>
    <div className="mb-6 flex flex-wrap items-end justify-between gap-x-10 gap-y-4">
      <div><h1 className="page-title">Portfolio</h1>
        <p className="lead mt-2">{ready ? held?.text ?? data.text : mode === "own" && !body ? EMPTY : "Loading the holdings…"}</p></div>
      {body && <Link to="/scenarios" className="primary print:hidden">Stress test {WORDS[mode].it}<ArrowRight aria-hidden size={16} /></Link>}
    </div>
    <div className="mb-7 grid gap-3"><Modes />
      {data && <BasisLine basis={data.basis}>{mode === "benchmark" && <FundSize standard={data.fund_bn} />}</BasisLine>}</div>
    {mode === "own" ? <div className="grid grid-cols-1 items-start gap-7 lg:grid-cols-[19rem_minmax(0,1fr)]">
      <Inputs markets={list.data.countries} />
      {!body ? <p className="py-16 text-center text-muted">{total > 0 || bad.length ? "Fix the weights to see the results." : "Enter a weight, or start from the example."}</p>
        : failed ?? (data ? <Stack><Results data={data} /></Stack> : <Loading />)}
    </div> : failed ?? (!ready ? <Loading /> : held ? <Research data={data} held={held} /> : <Stack><Results data={data} /><About data={data} /></Stack>)}
  </>;
}
