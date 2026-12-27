import type { GlobalData, GlobalSeries } from "./api";
import { useApi } from "./api";
import { day, Failure, fmt, Loading, Panel, signed, Warning } from "./ui";

const WHY: Record<string, string> = {
  DFF: "Sets the cost of short-term borrowing in dollars.",
  DGS10: "The base for pricing dollar bonds. Higher yields can draw money away from emerging markets.",
  DFII10: "The 10-year yield after expected inflation: what investors earn at home in real terms.",
  DCOILBRENTEU: "Higher prices help fuel exporters such as Saudi Arabia and hurt importers such as India.",
};
const change = (s: GlobalSeries, v: number | null) => (v == null ? "–" : `${signed(v, s.kind === "percent" ? 1 : 2)}${s.kind === "percent" ? "%" : " points"}`);

function Spark({ s }: { s: GlobalSeries }) {
  const v = s.history.map((h) => h.value), low = Math.min(...v), high = Math.max(...v);
  if (v.length < 2) return null;
  const points = v.map((y, k) => `${(k / (v.length - 1)) * 100},${29 - ((y - low) / (high - low || 1)) * 28}`).join(" ");
  return (
    <figure className="mt-3">
      <svg viewBox="0 0 100 30" preserveAspectRatio="none" className="h-14 w-full" role="img"
        aria-label={`${s.name} since ${day(s.history[0].date)}: lowest ${fmt(low, 2)}, highest ${fmt(high, 2)}, now ${fmt(s.value, 2)}`}>
        <polyline points={points} fill="none" stroke="var(--color-ink)" strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
      </svg>
      <figcaption className="mt-1 text-xs text-muted">Range since {day(s.history[0].date)}: {fmt(low, 2)} to {fmt(high, 2)}</figcaption>
    </figure>);
}

export const useGlobal = () => useApi<GlobalData>("/api/global");

/** Live FRED figures. The server fetches them for each visit and never stores them. */
export default function Global({ className }: { className?: string }) {
  const { data, error, retry } = useGlobal();
  if (data && (data.state === "off" || data.state === "demo")) return null;
  return (
    <Panel title="Global conditions" className={`print:hidden ${className ?? ""}`} note="US interest rates and oil affect every emerging market. They are background only and do not change any country's score.">
      {error ? <Failure message={error} retry={retry} /> : !data ? <Loading />
        : <>
          {data.errors.length > 0 && <div role="alert" className="mb-4 space-y-1">{data.errors.map((e) => <Warning key={e}>{e}</Warning>)}
            <button type="button" className="field" onClick={retry}>Try again</button></div>}
          <div className="grid gap-x-8 gap-y-7 sm:grid-cols-2 xl:grid-cols-4">{data.series.map((s) => (
            <section key={s.id} className="flex flex-col text-sm">
              <h3 className="text-muted">{s.name}</h3>
              <p className="mt-0.5"><strong className="text-[26px] leading-tight font-semibold tracking-[-0.01em]">{fmt(s.value, 2)}</strong> <span className="text-muted">{s.unit}</span></p>
              <p className="text-note text-muted">{change(s, s.change_3m)} in 3 months<br />{change(s, s.change_12m)} in 12 months</p>
              <Spark s={s} />
              <p className="mt-2 text-note text-muted">{WHY[s.id]} <a className="link" href={s.url} target="_blank" rel="noreferrer">{s.publisher} via FRED®</a>, <span className="whitespace-nowrap">{day(s.date)}</span></p>
            </section>))}</div>
          <p className="mt-5 text-note text-muted">Fetched directly from FRED® and never stored. Using this panel means you accept the <a className="link" href="https://fred.stlouisfed.org/docs/api/terms_of_use.html" target="_blank" rel="noreferrer">FRED® API Terms of Use</a>. This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.</p>
        </>}
    </Panel>);
}
