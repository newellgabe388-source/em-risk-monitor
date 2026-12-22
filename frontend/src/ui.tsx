import type { ReactNode } from "react";
import type { Headline, Mover, Num, Source, Status, Summary } from "./api";

export const fmt = (v: Num | undefined, digits = 1) =>
  v == null ? "–" : v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits, signDisplay: "negative" }).replace("-", "−");
/** Governance indices span about 5 points, so they need a second decimal. */
export const decimals = (unit: string) => (unit.startsWith("index") ? 2 : 1);
export const signed = (v: Num, digits = 1) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${fmt(Math.abs(v), digits)}`);
export const day = (iso: string | null) =>
  iso ? new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" }) : "–";
export const pct = (v: number) => `${Math.round(v * 100)}%`;

export const BANDS = ["Lower", "Moderate", "Elevated", "High"];
export const bandColor = (band: string | null) => {
  const k = band ? BANDS.indexOf(band) : -1;
  return k < 0 ? "var(--color-axis)" : `var(--color-band-${k + 1})`;
};

export function Panel({ title, note, action, children, className = "" }:
  { title: string; note?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`min-w-0 rounded-lg border border-line bg-panel p-4 sm:p-5 ${className}`}>
      <div className="mb-3 flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          {note && <p className="mt-0.5 max-w-prose text-sm text-muted">{note}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

/** A wide table that scrolls sideways on small screens. The tab stop lets keyboard users scroll it too. */
export function Scroll({ label, children }: { label: string; children: ReactNode }) {
  return <div role="region" aria-label={label} tabIndex={0} className="relative overflow-x-auto">{children}</div>;
}

export function Loading() {
  return <p role="status" className="py-16 text-center text-muted">Loading…</p>;
}

export function Failure({ message, retry }: { message: string; retry: () => void }) {
  return (
    <div role="alert" className="mx-auto max-w-xl rounded-lg border border-line bg-panel p-6">
      <h2 className="font-semibold">Could not load this page</h2>
      <p className="mt-1 text-sm text-muted">{message}</p>
      {message.startsWith("No data yet") &&
        <pre className="mt-3 overflow-x-auto rounded bg-raised p-3 text-sm">make refresh</pre>}
      <button onClick={retry} className="field mt-4 cursor-pointer hover:border-accent">Try again</button>
    </div>
  );
}

export function Band({ band }: { band: string | null }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span aria-hidden className="size-2.5 rounded-sm" style={{ background: bandColor(band) }} />
      {band ?? "Insufficient data"}
    </span>
  );
}

const STATUS: Record<Status, [string, string]> = {
  delayed: ["Delayed", "Daily or monthly data, published with a lag. This app has no live feed."],
  historical: ["Historical", "Annual data for a completed year."],
  stale: ["Stale, not used", "Older than the limit for this indicator, so it does not affect the score."],
  missing: ["Missing", "The source has no value for this country."],
  not_connected: ["Not connected", "Part of the framework, but no data source is connected yet."],
  demonstration: ["Demonstration", "Synthetic value for testing. Not real data."],
};
export function StatusTag({ status }: { status: Status }) {
  const [label, title] = STATUS[status];
  const bad = status !== "delayed" && status !== "historical";
  return <span title={title} className={`whitespace-nowrap text-xs ${bad ? "text-warn" : "text-muted"}`}>{bad ? "⚠ " : ""}{label}</span>;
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
      <div className="absolute top-1/2 h-2 -translate-y-1/2 rounded-sm bg-muted/60" style={{ left: `${wl}%`, width: `${Math.max(wh - wl, 0.5)}%` }} />
      <div className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-panel bg-ink" style={{ left: `${s.score}%` }} />
    </div>
  );
}

/** Bars left and right of zero: how much each indicator moved the score. */
export function Movers({ rows, showCountry }: { rows: Mover[]; showCountry?: boolean }) {
  if (!rows.length) return <p className="text-sm text-muted">No change to report. Either nothing moved, or one of the two dates has too little data.</p>;
  const max = Math.max(...rows.map((r) => Math.abs(r.delta)));
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r.iso3 + r.indicator} className="text-sm">
          <div className="flex items-baseline justify-between gap-3">
            <span>{showCountry && <strong className="font-semibold">{r.country}: </strong>}{r.name}</span>
            <span className="num whitespace-nowrap">{signed(r.delta, 1)} pts</span>
          </div>
          <div className="relative my-1 h-2" aria-hidden>
            <div className="absolute inset-y-0 left-1/2 w-px bg-axis" />
            <div className={`absolute inset-y-0 ${r.delta > 0 ? "left-1/2 rounded-r bg-up" : "right-1/2 rounded-l bg-down"}`}
              style={{ width: `${(Math.abs(r.delta) / max) * 50}%` }} />
          </div>
          <p className="text-xs text-muted">
            {r.value == null || r.value_year_ago == null ? "Data became available or expired between the two dates"
              : `${fmt(r.value_year_ago, decimals(r.unit))} → ${fmt(r.value, decimals(r.unit))} (${r.unit}), ${day(r.obs_date_year_ago)} to ${day(r.obs_date)}`}
          </p>
        </li>
      ))}
    </ul>
  );
}

export function Headlines({ rows, showCountry }: { rows: Headline[]; showCountry?: boolean }) {
  return <>
    {rows.length === 0 ? <p className="text-sm text-muted">No matching headlines are stored. That can mean a quiet period, or that the news service did not answer. See Data freshness on the overview.</p>
      : <ul className="space-y-2.5">{rows.map((n) => (
        <li key={n.iso3 + n.url} className="text-sm">{showCountry && <strong className="font-semibold">{n.country}: </strong>}
          <a className="link" href={n.url} target="_blank" rel="noreferrer">{n.title}</a>
          <span className="block text-xs text-muted">{n.domain}, first seen {day(n.seen_at)}</span></li>))}</ul>}
    <p className="mt-3 text-xs text-muted">Found through the <a className="link" href="https://www.gdeltproject.org/" target="_blank" rel="noreferrer">GDELT Project</a> by keyword, not checked by hand. Headlines never affect a score.</p>
  </>;
}

export function Sources({ rows }: { rows: Source[] }) {
  return (
    <Scroll label="Data freshness">
      <table className="w-full text-sm">
        <thead><tr className="border-b border-line">
          <th className="py-2 pr-4">Source</th><th className="pr-4">Last refresh</th><th className="pr-4">Last success</th>
          <th className="pr-4">Newest value</th><th className="num">Items stored</th></tr></thead>
        <tbody>{rows.map((s) => (
          <tr key={s.source} className="border-b border-line/60 align-top">
            <td className="py-2 pr-4">{s.source}</td>
            <td className="py-2 pr-4">
              {s.status === "ok" ? "Complete" : <span className="text-warn">⚠ {s.status === "partial" ? "Incomplete" : s.observations > 0 ? "Failed, showing earlier data" : "Failed, nothing stored yet"}</span>}
              {s.errors && <details className="text-xs text-muted"><summary className="cursor-pointer">Details</summary>{s.errors}</details>}
            </td>
            <td className="py-2 pr-4 whitespace-nowrap">{day(s.last_success)}</td>
            <td className="py-2 pr-4 whitespace-nowrap">{day(s.latest_observation)}</td>
            <td className="num py-2">{s.observations.toLocaleString("en-US")}</td>
          </tr>))}</tbody>
      </table>
    </Scroll>
  );
}
