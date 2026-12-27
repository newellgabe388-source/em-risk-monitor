import { useState } from "react";
import { Link } from "react-router-dom";
import { type EquityAnswer, type EquityData, type Market, type Num, type Overview, useApi } from "./api";
import { Change, day, Score, ScoreGuide, Scroll, signed, sorted, SortHead, split, Warning } from "./ui";

const move = (v: Num, digits: number) => v == null ? <span className="text-muted">–</span>
  : <span className={v < 0 ? "text-worse" : v > 0 ? "text-better" : ""}>{signed(v, digits)}%</span>;

function Highlight({ label, date, market, value, fx = false, loading = false }: {
  label: string; date?: string | null; market?: Market; value: Num; fx?: boolean; loading?: boolean;
}) {
  return <div className={fx ? "" : "print:hidden"}>
    <p className="text-note font-medium text-muted">{label}</p>
    <div className="mt-1 flex flex-wrap items-baseline gap-x-2 font-semibold">
      {market && value != null ? <>
        <span className="text-[23px] leading-tight tracking-tight tabular-nums sm:text-[26px]">{move(value, fx ? 2 : 1)}</span>
        <Link className="text-sm hover:text-accent hover:underline" to={`/country/${market.iso3}`}>{market.name}{fx && <span className="hidden text-note font-normal text-muted sm:inline"> · {market.currency}</span>}</Link>
      </> : <span className="text-sm">{loading ? "Loading…" : date ? "No move to show" : "Unavailable"}</span>}
    </div>
    {date && <p className="mt-1 text-note text-muted">{day(date)}</p>}
  </div>;
}

type DailyAnswer = Exclude<EquityAnswer, EquityData> | (Pick<EquityData, "state" | "errors" | "end" | "share_mover"> & {
  markets: { iso3: string; performance: { day: Num } }[];
});

/** Latest published changes, on their own calendars. A missing return never becomes zero. */
export default function DailyMarkets({ data, active, setActive }: {
  data: Overview; active: string | null; setActive: (iso3: string | null) => void;
}) {
  const daily = useApi<DailyAnswer>("/api/equity/daily?brief=true");
  const live = !daily.loading && daily.data?.state === "ok" ? daily.data : null;
  const loading = daily.loading || (!daily.data && !daily.error);
  const failed = !!daily.error || daily.data?.state === "failed" || daily.data?.state === "empty";
  const shares = new Map(live?.markets.map((m) => [m.iso3, m.performance.day]));
  const shareMover = data.countries.find((c) => c.included && c.iso3 === live?.share_mover);
  const fxMover = data.countries.find((c) => c.included && c.iso3 === data.monitor.fx_mover);
  const showShares = !!live || loading || failed;
  const { fx_end, fx_stale, fx_starts, equity_end, fx_sources } = data.monitor;
  const fxIssue = data.sources.some((s) => fx_sources.some((x) => x.name === s.source) && s.status !== "ok");
  const currency = (c: Market) => fx_stale || !fx_end || !fx_starts[1] ? null : c.fx_moves[1];
  const [sort, setSort] = useState({ key: "score", descending: true });
  const value = (c: Market) => sort.key === "shares" ? shares.get(c.iso3) ?? null : sort.key === "fx" ? currency(c)
    : sort.key === "change" ? c.change_30d : c.score;
  const [listed, others] = split(data.countries).map((rows) => sorted(rows, value, sort.descending));
  const header = (name: string, label: string, caption: string, className?: string) =>
    <SortHead name={name} label={label} caption={caption} sort={sort} change={setSort} align="right" className={className} />;
  // Both return columns use the same scale. The bars are purely visual.
  const limit = Math.max(0.01, ...data.countries.flatMap((c) => [Math.abs(currency(c) ?? 0), Math.abs(shares.get(c.iso3) ?? 0)]));
  const returns = (v: Num, digits: number) => <span className="flex items-center justify-end gap-1">
    <span aria-hidden className="relative hidden h-4 w-10 @min-[34rem]:block">
      <span className="absolute inset-y-0 left-1/2 w-px bg-axis" />
      {v != null && <span className={`absolute top-1 h-2 ${v < 0 ? "right-1/2 rounded-l bg-up" : "left-1/2 rounded-r bg-down"}`}
        style={{ width: `${Math.abs(v) * 50 / limit}%` }} />}
    </span>
    <span className={digits === 1 ? "sm:min-w-13" : "sm:min-w-15"}>{move(v, digits)}</span>
  </span>;
  const line = (c: Market) => {
    const fx = currency(c);
    return <tr key={c.iso3} className={`relative border-b border-line/70 hover:bg-raised/60 ${active === c.iso3 ? "bg-raised" : ""}`}
      onPointerEnter={(e) => { if (e.pointerType === "mouse") setActive(c.iso3); }} onPointerLeave={() => setActive(null)}>
      <th scope="row" className="py-1.5 pr-1 font-medium text-ink @min-[18rem]:whitespace-nowrap">
        <Link to={`/country/${c.iso3}`} className="block after:absolute after:inset-0 after:z-10 hover:text-accent hover:underline"
          onFocus={() => setActive(c.iso3)} onBlur={() => setActive(null)}>{c.name}</Link>
      </th>
      {showShares && <td className="num px-1.5 font-medium print:hidden">{loading ? "…" : returns(shares.get(c.iso3) ?? null, 1)}</td>}
      <td className="num px-1.5">{returns(fx, 2)}</td>
      <td className="num px-1.5">
        <span className="flex items-center justify-end gap-x-1 @min-[29rem]:gap-x-2 @max-[20rem]:flex-col @max-[20rem]:py-1">
          <span className="text-xs text-muted sm:text-note">{c.band ?? "No score"}</span>
          {c.score != null && <Score value={c.score} digits={1} className="px-1.5! @max-[21rem]:px-0.75!" />}
        </span>
      </td>
      <td className="num hidden px-1.5 sm:table-cell"><Change value={c.change_30d} /></td>
    </tr>;
  };
  return <div className="@container min-w-0">
    <div className={`mb-3 grid gap-3 border-b border-line pb-3 ${showShares ? "grid-cols-2 print:grid-cols-1" : ""}`}>
      {showShares && <Highlight label="Largest share move" date={live?.end} market={shareMover}
        value={shareMover ? shares.get(shareMover.iso3) ?? null : null} loading={loading} />}
      <Highlight fx label="Largest currency move" date={fx_end} market={fxMover} value={fxMover ? currency(fxMover) : null} />
    </div>
    <div className="mb-3"><ScoreGuide /></div>
    <Scroll label="Country ranking">
      <table className="daily-table w-full text-note sm:text-sm">
        <caption className="sr-only">One-day changes in US dollars, country risk scores and score changes in points over 30 days</caption>
        <thead><tr className="border-b border-line text-note">
          <th className="align-top font-semibold text-ink">Market</th>
          {showShares && header("shares", "Shares", "1 day", "print:hidden")}
          {header("fx", "Currency", "1 day")}
          {header("score", "Risk", "Out of 100")}
          {header("change", "Risk change", "30 days · points", "max-sm:hidden")}
        </tr></thead>
        <tbody>{listed.map(line)}</tbody>
        {others.length > 0 && <tbody>
          <tr><th scope="rowgroup" colSpan={showShares ? 5 : 4} className="py-1.5 text-xs">Outside the {data.classification.short} emerging list</th></tr>
          {others.map(line)}
        </tbody>}
      </table>
    </Scroll>
    <div className="mt-3 space-y-1.5 text-note text-muted">
      {(fxIssue || fx_stale) && <Warning>{fx_stale ? "Currency data is too old to show a move." : "Some currency downloads failed. Check the dates before using these moves."}</Warning>}
      {(failed || !!live?.errors.length) && <div role="alert" className="print:hidden"><Warning>
        {failed ? "Daily share indexes could not be loaded." : "Some daily share indexes could not be loaded."}{" "}
        <button type="button" className="link cursor-pointer" onClick={daily.retry}>Try again</button></Warning></div>}
      <p>One trading day in US dollars. A dash means unavailable.{live && <span className="print:hidden"> Nasdaq indexes are for personal use.</span>}</p>
      {equity_end && <p>Monthly fund returns through {day(equity_end)}. <Link className="link" to="/equity">Compare equity markets</Link></p>}
    </div>
  </div>;
}
