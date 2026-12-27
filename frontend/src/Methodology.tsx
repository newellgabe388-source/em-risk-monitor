import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { type Methodology as Data, useApi } from "./api";
import { day, Failure, fmt, Loading, minus, Panel, pct, Scroll, Sources } from "./ui";
import { ListSwitch, useWeights } from "./weights";

function WeightEditor({ data }: { data: Data }) {
  const { weights, setWeights } = useWeights();
  const standard = Object.fromEntries(data.categories.map((c) => [c.id, Math.round(c.weight * 100)]));
  const [draft, setDraft] = useState<Record<string, number>>(weights ?? standard);
  const total = Object.values(draft).reduce((a, b) => a + b, 0);
  return (
    <form onSubmit={(e) => { e.preventDefault(); if (total > 0) setWeights(draft); }}>
      <ul className="grid gap-x-12 gap-y-5 md:grid-cols-2">{data.categories.map((c) => (
        <li key={c.id}><label className="block text-sm">
          <span className="flex justify-between gap-3"><span className="font-medium">{c.name}</span><span className="font-semibold tabular-nums">{total ? pct((draft[c.id] ?? 0) / total) : "–"}</span></span>
          <span className="block text-note text-muted">{c.covers}</span>
          <input type="range" min={0} max={50} value={draft[c.id] ?? 0} className="mt-1 w-full accent-accent"
            onChange={(e) => setDraft({ ...draft, [c.id]: Number(e.target.value) })} />
        </label></li>))}</ul>
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button disabled={!total} className="primary disabled:opacity-50">Apply these weights</button>
        <button type="button" className="field py-2!" onClick={() => { setWeights(null); setDraft(standard); }}>Restore defaults</button>
        <span className="text-note text-muted">{total ? "Weights always add up to 100% and apply to every page in this browser." : "At least one weight must be above zero."}</span>
      </div>
    </form>
  );
}

/** Which markets count as emerging, for whom, since when and according to which document. */
function Classification({ data }: { data: Data["classification"] }) {
  return <Panel title="Which markets count as emerging" id="classification" className="lg:col-span-2"
    action={<ListSwitch value={data.id} options={data.providers} />}
    note={`Averages, ranks and flags cover the markets that the chosen list calls emerging. ${data.providers[0].name} is the default, because CalPERS states that its public equity benchmark is a customised FTSE index. The list never changes a score.`}>
    <Scroll label="Classes by index provider"><table className="w-full text-sm sm:min-w-2xl">
      <thead><tr className="border-b border-line text-note"><th className="pr-4">Market</th>{data.providers.map((p) => <th key={p.id} className="pr-4">{p.name}</th>)}</tr></thead>
      <tbody>{data.markets.map((m) => <tr key={m.iso3} className="border-b border-line/60 align-top last:border-0">
        <th scope="row" className="py-2 pr-4 font-medium text-ink">{m.name}</th>
        {m.classes.map((c) => <td key={c.id} className="py-2 pr-4">{c.class_name}{c.since && ` since ${c.since}`}
          {c.note && <span className="block text-note text-muted">{c.note}</span>}</td>)}</tr>)}</tbody>
    </table></Scroll>
    <ul className="mt-4 space-y-1 text-note text-muted">{data.providers.map((p) => <li key={p.id}>
      {p.name}: <a className="link" href={p.url} target="_blank" rel="noreferrer">{p.document}</a>, published {day(p.published)}, checked {day(p.checked)}.</li>)}</ul>
  </Panel>;
}

type Measure = [name: string, formula: ReactNode, reason: string];

const SHARES: Measure[] = [
  ["Return", "(1 + r₁) × (1 + r₂) × … − 1, where r is the return of each month. Beyond one year, the compound average per year.", "What an investor earned, dividends included. Every other measure is built on it."],
  ["Return against the benchmark", "Return of the market − return of the emerging market fund, both in US dollars.", "A pension fund is judged against its benchmark. A gain that trails it still counts as a shortfall."],
  ["Local money and currency effect", "Value in dollars × local currency per dollar = value in local money. Currency effect = return in dollars − return in local money.", "Pensions are paid in dollars. This splits what the companies did from what the exchange rate did."],
  ["Volatility", "Standard deviation of the monthly returns × √12. For daily returns, × √252.", "The usual unit of risk. Funds set their mix of assets, their forecasts and their limits in it."],
  ["Largest fall (maximum drawdown)", "Lowest value of: level ÷ highest level so far − 1.", "Shows how deep a loss was and how long it lasted. A fund that pays pensions cannot always wait for the recovery."],
  ["Sharpe ratio", "Average of (return − return on cash) ÷ its standard deviation × √12. Cash is the three-month US Treasury yield.", "Reward for each unit of risk, so a calm market and a wild one can be compared."],
  ["Beta", "Covariance of the market and the benchmark ÷ variance of the benchmark.", "Separates the risk that comes with the benchmark from the risk that a choice of market adds."],
  ["Value at risk, 95%", "The loss that was exceeded in 5% of the periods: the 5th percentile of past returns, with its sign reversed. It needs at least 60 returns.", "States a bad month as an amount of money. It says nothing about how bad the other 5% can get."],
  ["Conditional value at risk", "Average loss in the periods at or beyond the value at risk.", "Fills that gap: how much was lost, on average, when things went really wrong."],
  ["Correlation", "Covariance of two markets ÷ the product of their standard deviations. The rolling one uses the last 24 months, or 52 weeks.", "Spreading money protects only if markets do not fall together. Correlations tend to rise in a crisis, when protection is needed most."],
];

const MIX: Measure[] = [
  ["Risk score of a portfolio", "Sum of: share × country score, over the markets with a score.", "The average country risk of what is held. It ignores how markets move together, so it gives no credit for spreading."],
  ["Concentration (HHI)", "Sum of the squared shares. 1 ÷ that sum is the number of equal holdings that would be as concentrated.", "Shows how much depends on a few markets or companies, however many names are on the list."],
  ["Volatility of a portfolio", "Square root of the sum, over every pair of markets, of: weight × weight × covariance, × √12.", "Counts how markets move together. That is why it is lower than the average volatility of its parts."],
  ["A market's part of the volatility", "Weight × covariance of the market with the whole portfolio ÷ variance of the portfolio. The parts add up to 100%.", "Shows which holding uses up the risk budget. That is often not the largest one."],
  ["Tracking error from country weights", "Standard deviation of the sum of: (weight − weight in the index fund) × return, × √12.", "The risk of ending up away from the benchmark. Large funds set a limit for it."],
  ["Value at risk in dollars", "Value at risk of the portfolio's own past returns × value of the holdings that have a fund.", "Turns a percentage into an amount that a board can weigh against what the plan can bear."],
  ["Stress tests for shares", "Sum of: weight × assumed fall × beta, or × the market's reaction to Taiwan's shares. A repeat uses the returns of those months.", "Looks at events that the last five years may not contain, without claiming how likely they are."],
];

/** Three columns on a wide screen. On a phone, each measure is a short block of text. */
const Measures = ({ rows }: { rows: Measure[] }) => <>
  <div aria-hidden className="grid grid-cols-[11rem_1fr_1fr] gap-x-8 border-b border-line pb-2 text-note font-medium text-muted max-md:hidden">
    <span>Measure</span><span>How it is worked out</span><span>Why it matters to a large investor</span></div>
  <dl className="text-sm">{rows.map(([name, formula, reason]) => <div key={name} className="grid gap-x-8 gap-y-1 border-b border-line/60 py-3 last:border-0 last:pb-0 max-md:first:pt-0 md:grid-cols-[11rem_1fr_1fr]">
    <dt className="font-medium">{name}</dt><dd>{formula}</dd>
    <dd className="text-muted"><span className="font-medium md:hidden">Why it matters: </span>{reason}</dd></div>)}</dl></>;

/** Formulas and limits of everything that is about shares. */
function Shares() {
  const point = (name: string, text: ReactNode) => <p><strong className="font-medium text-ink">{name}.</strong> {text}</p>;
  return <>
    <div className="mt-4 lg:col-span-2"><h2 className="text-2xl font-semibold tracking-[-0.02em]">Shares and portfolios</h2>
      <p className="lead mt-2">These measures describe what share prices did. They are kept apart from the country score and never change it.</p></div>
    <Panel title="Share market measures" id="equity" className="lg:col-span-2"
      note={<>Used on the <Link className="link" to="/equity">Equity markets</Link> page. A US fund stands in for each market, in US dollars and with dividends. The daily view uses Nasdaq's indexes, and weekly returns for beta and correlation, because markets close at different hours.</>}>
      <Measures rows={SHARES} /></Panel>
    <Panel title="Portfolio measures" id="portfolio" className="lg:col-span-2"
      note={<>Used on the <Link className="link" to="/portfolio">Portfolio</Link> and <Link className="link" to="/scenarios">Scenarios</Link> pages, in the same way for all three portfolios. They use the last 60 months.</>}>
      <Measures rows={MIX} /></Panel>
    <Panel title="Three portfolios, kept apart">
      <div className="space-y-3 text-sm text-muted">
        {point("CalPERS' disclosed shares", "The list of securities that CalPERS publishes once a year. It gives a name, a number of shares and a value, but no country. This project finds the country by comparing each line with the holdings that index funds report for the same day: first by price and name, then by name, then by hand with a written reason. What cannot be matched stays without a country.")}
        {point("Index fund", "The country weights of Vanguard's FTSE emerging markets fund. CalPERS does not publish what its four emerging market portfolios hold, so this is an estimate and is labelled as one on every page.")}
        {point("Your own mix", "Weights that you enter. They are saved in your browser only.")}
      </div>
    </Panel>
    <Panel title="What the share data cannot show">
      <div className="space-y-3 text-sm text-muted">
        {point("A fund is not the market", "Costs are already taken off, reports arrive one to four months late, and many index rules limit the largest companies.")}
        {point("Five years is short", "Sixty months leave out 2008 and early 2020. Value at risk rests on the three or four worst of them, so it is rough.")}
        {point("Weights stand still", "The volatility of a portfolio applies its latest weights to every past month.")}
        {point("Calm times mislead", "Betas and correlations are averages over those five years. In a crisis markets move together more, and losses can be larger than these figures suggest.")}
      </div>
    </Panel>
  </>;
}

/** Credits in the form that the sources ask for. DATA_SOURCES.md has the terms of each one. */
function Credits({ year }: { year: string }) {
  const to = (href: string, text: string) => <a className="link" href={href} target="_blank" rel="noreferrer">{text}</a>;
  const rows: [string, ReactNode][] = [
    ["World Bank, IMF, BIS and ECB", <>Economic data and exchange rates, used under the terms of each institution. Most World Bank data are licensed under {to("https://creativecommons.org/licenses/by/4.0/", "CC BY 4.0")}.</>],
    ["Taiwan's public agencies", <>Central Bank of the Republic of China (Taiwan), Directorate-General of Budget, Accounting and Statistics, Ministry of Finance, and Taiwan Stock Exchange, {year}: exchange rate, discount rate, reserves, balance of payments, external debt, consumer prices, foreign trade, share index, share prices and listed companies. The open data is made available to the public under the {to("https://data.gov.tw/license", "Open Government Data License")}, version 1.0, and can be used when complying with its terms.</>],
    ["Geopolitical Risk Index", <>Caldara, Dario and Matteo Iacoviello (2022), "Measuring Geopolitical Risk," American Economic Review 112(4), pp. 1194–1225. Data from {to("https://www.matteoiacoviello.com/gpr.htm", "the authors' site")}.</>],
    ["US government", <>Fund reports from the {to("https://www.sec.gov/search-filings", "Securities and Exchange Commission")}, which anyone may copy and share, and interest rates from the Treasury.</>],
    ["CalPERS", <>Public reports, copied for educational use under its {to("https://www.calpers.ca.gov/conditions-of-use", "conditions of use")}. CalPERS has no part in this project and has not reviewed it.</>],
    ["Headlines", <>Found through the {to("https://www.gdeltproject.org/", "GDELT Project")}. Each headline belongs to its publisher.</>],
  ];
  return <Panel title="Credits and licences" id="credits" className="lg:col-span-2">
    <dl className="text-sm">{rows.map(([name, text]) => <div key={name} className="grid gap-x-8 gap-y-1 border-b border-line/60 py-3 first:pt-0 last:border-0 last:pb-0 md:grid-cols-[14rem_1fr]">
      <dt className="font-medium">{name}</dt><dd className="max-w-[95ch] text-pretty text-muted">{text}</dd></div>)}</dl></Panel>;
}

export default function Methodology() {
  const { data, error, retry } = useApi<Data>("/api/methodology");
  if (error) return <Failure message={error} retry={retry} />;
  if (!data) return <Loading />;
  const r = data.robustness;
  const indicators = data.categories.flatMap((c) => c.indicators), used = indicators.filter((i) => i.connected);
  const steps = [
    ["Collect", `Take the latest published value of ${used.length} public indicators. Projections are never used, and a value past its age limit counts as missing.`],
    ["Score", "Turn each value into 0 to 100 on a fixed curve, where 100 is high risk. The curves are listed below."],
    ["Combine", "Average the indicators within each of six risk factors, then average the factors with the weights below."],
    ["Show the gaps", `Leave missing data missing. A factor needs ${pct(data.min_category_coverage)} of its data and a market ${pct(data.min_total_coverage)}. The weights that remain are scaled up.`],
  ];
  return (
    <div className="grid grid-cols-1 gap-7 lg:grid-cols-2">
      <div className="lg:col-span-2"><h1 className="page-title">Methodology</h1>
        <p className="lead mt-2">Each market gets a score from 0 to 100, built from public data. Higher means more risk. The weights and curves are judgements, so they are all written down here and you can test your own.</p></div>
      <section aria-label="How a score is built" className="lg:col-span-2">
        <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{steps.map(([title, text], k) => <li key={title} className="surface p-5 text-sm">
          <h2 className="text-[15px] font-semibold"><span className="mr-2 text-muted">{k + 1}</span>{title}</h2><p className="mt-1.5 text-muted">{text}</p></li>)}</ol>
        <p className="mt-4 max-w-[95ch] text-sm text-muted">A score is not a default probability, a forecast or a credit rating. The bands ({data.bands.map((b, k) => `${b.label} ${k ? `from ${data.bands[k - 1].max}` : `below ${b.max}`}`).join(", ")}) only make scores easier to read.</p>
      </section>
      <Panel title="Risk factors and their weights" className="lg:col-span-2" note="Move a slider to see whether a conclusion survives. If it changes, it rests on opinion more than on data.">
        <WeightEditor data={data} />
      </Panel>
      <Classification data={data.classification} />
      <Panel title="Changes and flags">
        <div className="space-y-3 text-sm text-muted">
          <p><strong className="font-medium text-ink">Changes.</strong> 30-day and 12-month changes compare today with the same date then, using today's revised data. A 30-day change is shown only if both scores use the same indicators.</p>
          <p><strong className="font-medium text-ink">Flags.</strong> A market is flagged when its score is Elevated or High, when it rises at least three points in 30 days, or when its currency loses at least 2% in five trading days. These limits are illustrative, and a flag never changes a score.</p>
          <p><strong className="font-medium text-ink">Headlines.</strong> Found by keyword through GDELT and sorted by the risk factor they mention most. They are there for context and never change a score.</p>
        </div>
      </Panel>
      <Panel title="From country risk to a fund">
        <div className="space-y-3 text-sm text-muted">
          <p><strong className="font-medium text-ink">Currencies.</strong> Each change compares the dollar value at two <a className="link" href="https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html" target="_blank" rel="noreferrer">ECB reference dates</a>, worked out from the two euro rates. The score uses a separate BIS series.</p>
          <p><strong className="font-medium text-ink">Effect on a fund.</strong> The currency change times the share of the whole fund. A 5% holding and a 2% fall cost 0.10% of the fund, or 10 basis points, if nothing is hedged and local prices stand still.</p>
          <p><strong className="font-medium text-ink">Stress tests.</strong> Each test says whether its sensitivity is measured from history or assumed. They overlap and treat holdings as different assets, so they cannot be added up. Holdings known to be shares skip the tests for bonds.</p>
        </div>
      </Panel>
      <Panel title="Does the ranking hold with another method?" className="lg:col-span-2"
        note={<>The fixed curves used here, against scoring each market relative to the others. The two rankings have a correlation of <strong className="font-semibold text-ink">{fmt(r.spearman, 2)}</strong>, where 1 means the same order.</>}>
        <Scroll label="Ranking by two methods"><table className="w-full max-w-2xl text-sm">
          <thead><tr className="border-b border-line text-note"><th>Market</th><th className="num pl-4">Rank with fixed curves (used)</th><th className="num pl-4">Rank relative to the others</th></tr></thead>
          <tbody>{r.countries.map((c) => <tr key={c.iso3} className="border-b border-line/60 last:border-0"><th scope="row" className="py-1.5 font-medium whitespace-nowrap text-ink">{c.name}</th><td className="num">{c.rank ?? "–"}</td><td className="num">{c.percentile_rank ?? "–"}</td></tr>)}</tbody></table></Scroll>
      </Panel>
      <Panel title="Every indicator and its curve" className="lg:col-span-2" note={`${used.length} of ${indicators.length} indicators are in the score. The others count as missing data. Between two points on a curve, the score moves in a straight line.`}>
        <Scroll label="Indicators, weights and curves"><table className="w-full min-w-2xl text-sm sm:min-w-4xl">
          <thead><tr className="text-note"><th className="pr-4">Indicator</th><th className="num pr-6">Weight in factor</th><th className="pr-6">Value and score</th><th>Why it is included</th></tr></thead>
          {data.categories.map((c) => <tbody key={c.id}>
            <tr className="border-t border-line bg-raised/60"><th colSpan={4} scope="rowgroup" className="px-2 py-2 text-ink">{c.name}, {pct(c.active_weight)} of the score</th></tr>
            {c.indicators.map((i) => <tr key={i.id} className="border-t border-line/60 align-top">
              <td className="w-44 py-2.5 pr-4 sm:w-1/3"><span className="font-medium">{i.short}</span><span className="block text-note text-muted">{i.name}, {minus(i.unit)}</span>{!i.connected && <span className="block text-note text-warn">Not in the score</span>}</td>
              <td className="num py-2.5 pr-6">{pct(i.weight)}</td>
              <td className="py-2.5 pr-6">{i.connected ? i.points.map(([v, s]) => <span key={v} className="block whitespace-nowrap tabular-nums">{String(v).replace("-", "−")} scores {s}</span>) : "–"}</td>
              <td className="py-2.5 text-muted">{i.why}</td></tr>)}</tbody>)}
        </table></Scroll>
      </Panel>
      <Shares />
      <Panel title="Data status" className="lg:col-span-2" note={`As of the last download, ${day(data.sources[0]?.last_attempt ?? null)}.`}><Sources rows={data.sources} /></Panel>
      <Credits year={(data.sources[0]?.last_attempt ?? data.classification.providers[0].checked).slice(0, 4)} />
    </div>
  );
}
