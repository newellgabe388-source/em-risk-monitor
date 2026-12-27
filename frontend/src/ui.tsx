import { ArrowDown, ArrowUp, ChevronDown, CircleAlert } from "lucide-react";
import { createContext, Fragment, type ReactNode, useContext, useEffect, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import type { BandDef, FxSources, Headline, Mover, Num, Source, Status, Summary } from "./api";

// ---- numbers and dates --------------------------------------------------------------------------

export const fmt = (v: Num | undefined, digits = 1) =>
  v == null ? "–" : v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits, signDisplay: "negative" }).replace("-", "−");
/** Governance indices span about 5 points, so they need a second decimal. */
export const decimals = (unit: string) => (unit.startsWith("index") ? 2 : 1);
/** With a plus or minus sign, except for what rounds to zero. */
export const signed = (v: Num, digits = 1) => {
  if (v == null) return "–";
  const size = fmt(Math.abs(v), digits);
  return /[1-9]/.test(size) ? `${v > 0 ? "+" : "−"}${size}` : size;
};
/** Text from the server uses hyphens as minus signs. */
export const minus = (text: string) => text.replace(/(^|[\s(])-(?=\d)/g, "$1−");
export const pct = (v: number) => `${Math.round(v * 100)}%`;
/** For use inside a sentence: Inflation becomes inflation, GDP growth stays. */
export const lower = (name: string) => (/^.[A-Z]/.test(name) ? name : name[0].toLowerCase() + name.slice(1));
/** A value with its unit: 24.4%, 3.2 months of imports. Long index descriptions are left to the table. */
export const measure = (v: Num, unit: string) => `${fmt(v, decimals(unit))}${unit.startsWith("%") ? "%" : unit.startsWith("index") ? "" : ` ${unit}`}`;
/** A plain date as it is, or the reader's own date for a point in time. */
export const day = (iso: string | null) => !iso ? "–" : new Date(iso.length > 10 ? iso : `${iso}T00:00:00Z`)
  .toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric", timeZone: iso.length > 10 ? undefined : "UTC" });
export const month = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-US", { year: "numeric", month: "short", timeZone: "UTC" });
export const timestamp = (iso: string | null) => iso ? new Date(iso).toLocaleString("en-US",
  { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }) : "–";
export const ago = (iso: string | null) => {
  if (!iso) return "–";
  const minutes = Math.round((Date.now() - Date.parse(iso)) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 60 * 24) return `${Math.round(minutes / 60)} h ago`;
  const days = Math.round(minutes / 60 / 24);
  return days > 6 ? day(iso) : days === 1 ? "1 day ago" : `${days} days ago`;
};

// ---- risk bands ---------------------------------------------------------------------------------

/** The bands come from the risk model, so the page never has thresholds of its own. */
export const Bands = createContext<BandDef[]>([]);
export const useBands = () => useContext(Bands);
/** CSS class with a band's colours, 1 (lower) to 4 (high), or 0 without a score. */
export function useLevel() {
  const bands = useBands();
  return (score: Num | undefined) => {
    if (score == null || !bands.length) return "level-0";
    const k = bands.findIndex((b) => score < b.max);
    return `level-${k < 0 ? bands.length : k + 1}`;
  };
}

export function Band({ band }: { band: string | null }) {
  const k = useBands().findIndex((b) => b.label === band);
  return (
    <span className={`level-${k + 1} inline-flex items-center gap-1.5 whitespace-nowrap`}>
      <span aria-hidden className="size-2.5 rounded-[3px] bg-(--mark)" />{band ?? "Not enough data"}
    </span>
  );
}

export function BandKey() {
  const bands = useBands();
  return <ul className="flex flex-wrap gap-x-4 gap-y-1 text-note text-ink" aria-label="Risk bands">{bands.map((b, k) =>
    <li key={b.label} className="flex gap-1"><Band band={b.label} />
      <span className="text-muted">{k ? `from ${bands[k - 1].max}` : `below ${b.max}`}</span>
    </li>)}</ul>;
}

export function ScoreGuide() {
  return <details className="group text-note text-muted">
    <summary className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
      <span>Higher scores mean more country risk.</span>
      <span className="inline-flex items-center gap-1 font-medium text-accent group-hover:underline">
        How to read the score <ChevronDown aria-hidden size={14} className="group-open:rotate-180" />
      </span>
    </summary>
    <div className="mt-2 space-y-2 rounded-md bg-page p-3 leading-relaxed">
      <p><strong className="font-medium text-ink">Country risk runs from 0 to 100.</strong> The model weighs economic conditions, government finances, currency stress, foreign debt and trade, political stability and interest rates. It doesn't estimate your chance of losing money.</p>
      <BandKey />
      <p><strong className="font-medium text-ink">A plus sign on the risk change means risk rose.</strong> Changes are in points. The daily percentages show market returns. The score uses longer-term currency swings and declines, and excludes share prices and headlines.</p>
      <Link className="link" to="/methodology">See the indicators and weights</Link>
    </div>
  </details>;
}

/** A 0-100 score on its band's colour. */
export function Score({ value, digits = 0, className = "" }: { value: Num; digits?: number; className?: string }) {
  const level = useLevel();
  return <span className={`${level(value)} inline-block min-w-10 rounded bg-(--cell) px-2 py-0.5 text-center font-medium text-(--cell-ink) tabular-nums ${className}`}>{fmt(value, digits)}</span>;
}

/** The change of a score. Up is worse. */
export function Change({ value, digits = 1, className = "" }: { value: Num; digits?: number; className?: string }) {
  return <span className={`tabular-nums ${!value ? "text-muted" : value > 0 ? "text-worse" : "text-better"} ${className}`}>{signed(value, digits)}</span>;
}

/** The whole 0-100 scale with its bands, a score, last year's score and the range that missing data allows. */
export function Scale({ score, before, range, label, compact }:
  { score: Num; before?: Num; range?: [Num, Num]; label: string; compact?: boolean }) {
  const bands = useBands();
  const known = range && range[0] != null && range[1] != null && range[1] - range[0] >= 0.1;
  const text = score == null ? `${label}: not scored` : `${label}: ${fmt(score)} out of 100${before == null ? "" : `, ${fmt(before)} a year ago`}${known ? `. Missing data allows ${fmt(range[0], 0)} to ${fmt(range[1], 0)}` : ""}.`;
  return (
    <div role="img" aria-label={text} title={text} className="@container">
      <div className="relative h-7">
        {known && <span className="absolute top-1/2 h-4 -translate-y-1/2 rounded-sm bg-ink/12" style={{ left: `${range[0]}%`, width: `${range[1]! - range[0]!}%` }} />}
        <span className="absolute inset-x-0 top-1/2 flex h-2 -translate-y-1/2 gap-0.5">
          {bands.map((b, k) => <span key={b.label} className={`level-${k + 1} h-full bg-(--mark) first:rounded-l-full last:rounded-r-full`}
            style={{ width: `${b.max - (bands[k - 1]?.max ?? 0)}%` }} />)}
        </span>
        {before != null && <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink bg-panel" style={{ left: `${before}%` }} />}
        {score != null && <span className="absolute top-1/2 size-4.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] border-panel bg-ink shadow-[0_0_0_1px_var(--color-ink)]" style={{ left: `${score}%` }} />}
      </div>
      {/* The names of the bands, or just their limits where the names would run together. */}
      {!compact && <div className="relative mt-0.5 h-4 text-xs text-muted">
        {bands.map((b, k) => <span key={b.label} className="absolute whitespace-nowrap" style={{ left: `${bands[k - 1]?.max ?? 0}%` }}>
          <span className="hidden @min-[25rem]:inline">{b.label}</span><span className="@min-[25rem]:hidden">{bands[k - 1]?.max ?? 0}</span></span>)}
        <span className="absolute right-0 @min-[25rem]:hidden">100</span>
      </div>}
    </div>
  );
}

/** Score dot, range from varying the weights (thick) and range from missing data (thin), on 0-100. */
export function RangeBar({ s }: { s: Summary }) {
  if (s.score == null) return <span className="text-sm text-muted">Not scored</span>;
  const [lo, hi] = s.bounds;
  const [wl, wh] = [s.weight_range[0] ?? s.score, s.weight_range[1] ?? s.score];
  const label = `Score ${fmt(s.score)}. Varying the weights: ${fmt(wl)} to ${fmt(wh)}. Missing data: ${fmt(lo)} to ${fmt(hi)}.`;
  return (
    <div role="img" aria-label={label} title={label} className="relative h-5 w-full min-w-28">
      <div className="absolute inset-x-0 top-1/2 h-px bg-line" />
      <div className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-axis" style={{ left: `${lo}%`, width: `${hi - lo}%` }} />
      <div className="absolute top-1/2 h-2 -translate-y-1/2 rounded-sm bg-axis/70" style={{ left: `${wl}%`, width: `${Math.max(wh - wl, 0.5)}%` }} />
      <div className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-panel bg-ink" style={{ left: `${s.score}%` }} />
    </div>
  );
}

/** Markets on the chosen list of emerging markets, and the covered ones that are not on it. */
export const split = <T extends { included: boolean }>(rows: T[]) => [rows.filter((c) => c.included), rows.filter((c) => !c.included)] as const;

// ---- layout -------------------------------------------------------------------------------------

export function Segments<T extends string | number>({ label, value, options, change }:
  { label: string; value: T; options: [T, string][]; change: (v: T) => void }) {
  return <div role="group" aria-label={label} className="segments">
    {options.map(([v, text]) => <button key={v} type="button" aria-pressed={value === v} onClick={() => change(v)}>{text}</button>)}
  </div>;
}

export function Panel({ title, note, action, children, id, className = "" }:
  { title: string; note?: ReactNode; action?: ReactNode; children: ReactNode; id?: string; className?: string }) {
  const box = useRef<HTMLElement>(null), { hash } = useLocation();
  // A link to a panel, such as /#data. The panel may appear long after the address changed, so the browser cannot do this itself.
  useEffect(() => { if (id && hash === `#${id}`) box.current?.scrollIntoView(); }, [id, hash]);
  return (
    <section ref={box} id={id} className={`surface scroll-mt-4 p-4 sm:p-6 ${className}`}>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 className="text-lg leading-snug font-semibold tracking-[-0.01em]">{title}</h2>
          {note && <p className="mt-1 max-w-[84ch] text-sm text-muted">{note}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

/** One figure with its name above and what to know about it below. */
export function Stat({ label, children, note }: { label: string; children: ReactNode; note?: ReactNode }) {
  return <div className="min-w-0">
    <p className="text-sm text-muted">{label}</p>
    <p className="mt-0.5 text-[26px] leading-tight font-semibold tracking-[-0.01em]">{children}</p>
    {note && <p className="mt-0.5 text-note text-muted">{note}</p>}
  </div>;
}

/** A wide table that scrolls sideways on small screens. The tab stop lets keyboard users scroll it too. */
export function Scroll({ label, children }: { label: string; children: ReactNode }) {
  return <div role="region" aria-label={label} tabIndex={0} className="scroll-x relative">{children}</div>;
}

export function Warning({ children }: { children: ReactNode }) {
  return <p className="flex items-start gap-1.5 text-sm text-warn"><CircleAlert aria-hidden size={15} className="mt-[3px] shrink-0" /><span>{children}</span></p>;
}

/** Something to know before reading on, in a box of its own. */
export function Notice({ children, className = "", role }: { children: ReactNode; className?: string; role?: string }) {
  return <div role={role} className={`flex gap-2.5 rounded-md border border-warn/40 bg-warn/8 px-4 py-2.5 text-sm ${className}`}>
    <CircleAlert aria-hidden size={16} className="mt-0.5 shrink-0 text-warn" /><div>{children}</div></div>;
}

export function Loading() {
  return <p role="status" className="py-16 text-center text-muted">Loading…</p>;
}

export function Failure({ message, retry }: { message: string; retry: () => void }) {
  return (
    <div role="alert" className="surface mx-auto max-w-xl p-6">
      <h2 className="font-semibold">Could not load this page</h2>
      <p className="mt-1 text-sm text-muted">{message}</p>
      {message.startsWith("No data yet") &&
        <pre className="mt-3 overflow-x-auto rounded bg-raised p-3 text-sm">make refresh</pre>}
      <button type="button" onClick={retry} className="field mt-4">Try again</button>
    </div>
  );
}

// ---- shared content -----------------------------------------------------------------------------

const STATUS: Record<Status, [string, string]> = {
  delayed: ["Delayed", "Daily or monthly data, published with a lag."],
  historical: ["Annual", "Annual data for a completed year."],
  stale: ["Too old, not used", "Older than the limit for this indicator, so it does not affect the score."],
  missing: ["Missing", "The source has no value for this country."],
  not_connected: ["Not in the score", "Part of the framework, but kept out of the score for now. The Equity markets page shows it."],
  demonstration: ["Demonstration", "Synthetic value for testing. Not real data."],
};
export function StatusTag({ status }: { status: Status }) {
  const [label, title] = STATUS[status];
  const bad = status !== "delayed" && status !== "historical";
  return <span title={title} className={`inline-flex items-center gap-1 text-xs whitespace-nowrap ${bad ? "text-warn" : "text-muted"}`}>
    {bad && <CircleAlert aria-hidden size={12} />}{label}</span>;
}

/** Bars left and right of zero: how much each indicator moved the score. */
export function Movers({ rows, showCountry }: { rows: Mover[]; showCountry?: boolean }) {
  if (!rows.length) return <p className="text-sm text-muted">No change to report. Either nothing moved, or one of the two dates has too little data.</p>;
  const max = Math.max(...rows.map((r) => Math.abs(r.delta)));
  const oneWay = rows.every((r) => r.delta > 0);
  return (
    <ul className="space-y-4">
      {rows.map((r) => {
        const before = r.value_before ?? r.value_year_ago ?? null, since = r.obs_date_before ?? r.obs_date_year_ago ?? null;
        const width = `${(Math.abs(r.delta) / max) * (oneWay ? 100 : 50)}%`;
        return <li key={r.iso3 + r.indicator} className="text-sm">
          <div className="flex items-baseline justify-between gap-3">
            <span title={r.name}>{showCountry && <><Link className="font-semibold hover:text-accent hover:underline" to={`/country/${r.iso3}`}>{r.country}</Link>{" · "}</>}{r.short}</span>
            <span className="whitespace-nowrap"><Change value={r.delta} className="font-semibold" /> <span className="text-muted">points</span></span>
          </div>
          <div className="relative my-1.5 h-2" aria-hidden>
            <div className={`absolute inset-y-0 w-px bg-axis ${oneWay ? "left-0" : "left-1/2"}`} />
            <div className={`absolute inset-y-0 ${r.delta > 0 ? `rounded-r bg-up ${oneWay ? "left-0" : "left-1/2"}` : "right-1/2 rounded-l bg-down"}`} style={{ width }} />
          </div>
          <p className="text-note text-muted">
            {r.value == null || before == null ? "Data became available or expired between the two dates."
              : <>{measure(before, r.unit)} on {day(since)}, now {measure(r.value, r.unit)} ({day(r.obs_date)})</>}
          </p>
        </li>;
      })}
    </ul>
  );
}

export function Topic({ name }: { name: string }) {
  return <span className="rounded bg-raised px-1.5 py-px text-xs font-medium whitespace-nowrap text-muted">{name}</span>;
}

export function HeadlineLink({ n }: { n: Headline }) {
  return <>
    <a className="font-medium hover:text-accent hover:underline" href={n.url} target="_blank" rel="noreferrer">{n.title}</a>
    <span className="mt-1 flex flex-wrap items-center gap-x-2 text-note text-muted"><Topic name={n.topic} />{n.publisher}<span aria-hidden>·</span><time dateTime={n.seen_at} title={timestamp(n.seen_at)}>{ago(n.seen_at)}</time></span>
  </>;
}

export function NewsNote() {
  return <p className="mt-5 text-note text-muted">Found by keyword through the <a className="link" href="https://www.gdeltproject.org/" target="_blank" rel="noreferrer">GDELT Project</a>, not chosen by hand. The label is the risk factor a headline mentions most. Headlines never change a score.</p>;
}

export interface Sort { key: string; descending: boolean }
/** Largest or smallest first. Missing values always come last. */
export const sorted = <T,>(rows: T[], value: (row: T) => Num, descending: boolean) => [...rows].sort((a, b) => {
  const x = value(a), y = value(b);
  if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;
  return descending ? y - x : x - y;
});

/** A column heading that sorts its table. */
export function SortHead({ name, label, caption, sort, change, align = "center", className = "" }:
  { name: string; label: string; caption?: string; sort: Sort; change: (sort: Sort) => void; align?: "left" | "center" | "right"; className?: string }) {
  const active = sort.key === name, Icon = sort.descending ? ArrowDown : ArrowUp;
  return <th aria-sort={active ? sort.descending ? "descending" : "ascending" : undefined} className={`px-1.5 pb-2.5 align-top ${{ left: "text-left", center: "text-center", right: "text-right" }[align]} ${className}`}>
    <button type="button" className={`inline-flex cursor-pointer items-center gap-1 font-semibold whitespace-nowrap hover:text-accent print:whitespace-normal print:[text-align:inherit] ${active ? "text-accent" : "text-ink"}`}
      onClick={() => change({ key: name, descending: !active || !sort.descending })}>{label}{active && <Icon aria-hidden size={13} />}</button>
    {caption && <span className={`mt-0.5 block max-w-28 text-xs leading-snug max-sm:hidden ${{ left: "", center: "mx-auto", right: "ml-auto" }[align]}`}>{caption}</span>}
  </th>;
}

/** Who supplies the daily exchange rates, and which currencies have none. */
export function FxNote({ fx }: { fx: FxSources }) {
  return <>Calculated from the daily rates of {fx.fx_sources.map((s, k) => <Fragment key={s.name}>{k > 0 && " and "}<a className="link" href={s.url} target="_blank" rel="noreferrer">{s.name}</a>
    {k > 0 && ` (${s.currencies.join(", ")})`}</Fragment>)}.{fx.fx_missing.length > 0 && ` They do not include ${fx.fx_missing.join(" or ")}.`}</>;
}

export function Sources({ rows }: { rows: Source[] }) {
  return (
    <Scroll label="Data status">
      <table className="w-full min-w-2xl text-sm">
        <thead><tr className="border-b border-line text-note">
          <th className="py-2 pr-4">Source</th><th className="pr-4">Used for</th><th className="pr-4">Last download</th>
          <th className="pr-4">Last success</th><th className="pr-4">Newest value</th><th className="num">Items stored</th></tr></thead>
        <tbody>{rows.map((s) => (
          <tr key={s.source} className="border-b border-line/70 align-top last:border-0">
            <td className="py-2.5 pr-4 font-medium">{s.source}</td>
            <td className="py-2.5 pr-4 text-muted">{s.affects_scores ? "Scores" : "Context only"}</td>
            <td className="py-2.5 pr-4">
              {s.status === "ok" ? "Complete" : <Warning>{s.status === "partial" ? "Incomplete" : s.observations > 0 ? "Failed, showing earlier data" : "Failed, nothing stored yet"}</Warning>}
              {s.errors && <details className="mt-1 text-xs text-muted"><summary className="link">Details</summary>{s.errors}</details>}
            </td>
            <td className="py-2.5 pr-4 whitespace-nowrap">{timestamp(s.last_success)}</td>
            <td className="py-2.5 pr-4 whitespace-nowrap">{day(s.latest_observation)}</td>
            <td className="num py-2.5">{s.observations.toLocaleString("en-US")}</td>
          </tr>))}</tbody>
      </table>
    </Scroll>
  );
}
