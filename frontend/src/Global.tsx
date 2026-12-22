import type { GlobalData, GlobalSeries } from "./api";
import { useApi } from "./api";
import { day, Failure, fmt, Loading, Panel, signed } from "./ui";

const WHY: Record<string, string> = {
  DFF: "Sets the cost of short-term borrowing in dollars.",
  DGS10: "The base for pricing dollar bonds. Higher yields can draw money away from emerging markets.",
  DFII10: "The 10-year yield after expected inflation: what investors earn at home in real terms.",
  DCOILBRENTEU: "Higher prices help fuel exporters such as Saudi Arabia and hurt importers such as India.",
};
const change = (s: GlobalSeries, v: number | null) => (v == null ? "–" : `${signed(v, s.kind === "percent" ? 1 : 2)}${s.kind === "percent" ? "%" : " pts"}`);

function Spark({ s }: { s: GlobalSeries }) {
  const v = s.history.map((h) => h.value), low = Math.min(...v), high = Math.max(...v);
  if (v.length < 2) return null;
  const points = v.map((y, k) => `${(k / (v.length - 1)) * 100},${29 - ((y - low) / (high - low || 1)) * 28}`).join(" ");
  return (
    <figure className="mt-3">
      <svg viewBox="0 0 100 30" preserveAspectRatio="none" className="h-14 w-full" role="img"
        aria-label={`${s.name} since ${day(s.history[0].date)}: lowest ${fmt(low, 2)}, highest ${fmt(high, 2)}, now ${fmt(s.value, 2)}`}>
        <polyline points={points} fill="none" stroke="var(--color-series-1)" strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
      </svg>
      <figcaption className="text-xs text-muted">Since {day(s.history[0].date)}: {fmt(low, 2)} to {fmt(high, 2)}</figcaption>
    </figure>);
}

export const useGlobal = () => useApi<GlobalData>("/api/global");

/** Live FRED figures. The server fetches them for each visit and never stores them. */
export default function Global({ className }: { className?: string }) {
  const { data, error, retry } = useGlobal();
  return (
    <Panel title="Global conditions" className={className} note="Pressures that reach every emerging market. Context only: they are not part of any country's score.">
      {error ? <Failure message={error} retry={retry} /> : !data ? <Loading />
        : data.state === "off" ? <p className="max-w-prose text-sm text-muted">Not set up. Everything else works without it. To turn it on, see "Global conditions from FRED" in README.md.</p>
        : data.state === "demo" ? <p className="text-sm text-muted">Switched off for demonstration data.</p>
        : <>
          {data.errors.length > 0 && <div role="alert" className="mb-3 text-sm text-warn">{data.errors.map((e) => <p key={e}>⚠ {e}</p>)}
            <button className="field mt-2 cursor-pointer" onClick={retry}>Try again</button></div>}
          <div className="grid gap-6 sm:grid-cols-2 xl:grid-cols-4">{data.series.map((s) => (
            <section key={s.id} className="text-sm">
              <h3 className="text-muted">{s.name}</h3>
              <p><strong className="text-2xl font-semibold">{fmt(s.value, 2)}</strong> <span className="text-muted">{s.unit}</span></p>
              <p className="text-xs text-muted">{day(s.date)}</p>
              <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4"><dt className="text-muted">3 months</dt><dd>{change(s, s.change_3m)}</dd>
                <dt className="text-muted">12 months</dt><dd>{change(s, s.change_12m)}</dd></dl>
              <Spark s={s} />
              <p className="mt-2 text-xs text-muted">{WHY[s.id]} Source: <a className="link" href={s.url} target="_blank" rel="noreferrer">{s.publisher} via FRED®</a></p>
            </section>))}</div>
          <p className="mt-4 text-xs text-muted">Fetched from FRED® when you opened this page and not stored. Using this panel means you accept the <a className="link" href="https://fred.stlouisfed.org/docs/api/terms_of_use.html" target="_blank" rel="noreferrer">FRED® API Terms of Use</a>.</p>
        </>}
    </Panel>);
}
