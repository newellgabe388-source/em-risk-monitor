import { Link } from "react-router-dom";
import type { Market } from "./api";
import { Change, Score, split, useBands, useLevel } from "./ui";

/** Every market on one line: a hollow dot 12 months ago, a filled dot today. */
export default function Ranking({ countries, list, active, setActive }:
  { countries: Market[]; list: string; active: string | null; setActive: (iso3: string | null) => void }) {
  const bands = useBands(), level = useLevel();
  // The scale ends just above the highest value shown, so the dots use the whole width.
  const top = Math.min(100, Math.max(70, 10 * Math.ceil(Math.max(...countries.flatMap((c) => [c.score ?? 0, c.score_year_ago ?? 0])) / 10 + 0.3)));
  const at = (v: number) => `${(v / top) * 100}%`;
  const limits = bands.map((b) => b.max).filter((v) => v < top);
  const row = "grid grid-cols-[5.9rem_1fr_2.9rem_2.8rem] items-center gap-x-2 sm:grid-cols-[1.2rem_6.8rem_1fr_3.2rem_3.4rem]";
  const line = (c: Market) => {
    const from = c.score_year_ago ?? c.score, to = c.score ?? from;
    return <li key={c.iso3} className={`${row} ${level(c.score)} relative min-h-9 grow border-b border-line/70 text-sm last:border-0 ${active === c.iso3 ? "bg-raised" : ""}`}
      onPointerEnter={(e) => { if (e.pointerType === "mouse") setActive(c.iso3); }} onPointerLeave={() => setActive(null)}>
      <span className="hidden text-right text-note text-muted tabular-nums sm:block">{c.rank ?? "–"}</span>
      <Link to={`/country/${c.iso3}`} className="truncate font-medium after:absolute after:inset-0 hover:text-accent">{c.name}</Link>
      <span aria-hidden className="relative h-full min-h-9">
        {limits.map((v) => <span key={v} className="absolute inset-y-0 w-px bg-line" style={{ left: at(v) }} />)}
        {from != null && to != null && <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-(--mark)" style={{ left: at(Math.min(from, to)), width: at(Math.abs(to - from)) }} />}
        {c.score_year_ago != null && <span className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-(--mark) bg-panel" style={{ left: at(c.score_year_ago) }} />}
        {c.score != null && <span className="absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-panel bg-(--mark)" style={{ left: at(c.score) }} />}
      </span>
      <Score value={c.score} digits={1} className="px-1! text-note" />
      <Change value={c.change_12m} className="text-right text-note" />
    </li>;
  };
  const [emerging, others] = split(countries);
  return (
    <section aria-label="Country ranking" className="flex flex-col">
      <div className={`${row} items-end pb-1.5 text-note text-muted`}>
        <span className="sm:col-start-2">Market</span>
        <span className="relative h-4 text-xs" aria-hidden>{limits.map((v) => <span key={v} className="absolute -translate-x-1/2" style={{ left: at(v) }}>{v}</span>)}</span>
        <span className="text-center">Score</span><span className="text-right leading-tight">12 mo.</span>
      </div>
      <ol className="flex grow flex-col border-t border-line">{emerging.map(line)}</ol>
      {others.length > 0 && <>
        <p className="border-t border-line pt-2.5 pb-1 text-note text-muted">Also covered, not on the {list} emerging list</p>
        <ul className="flex flex-col">{others.map(line)}</ul></>}
      <p aria-hidden className="mt-2 flex flex-wrap gap-x-4 text-note text-muted">
        <span className="inline-flex items-center gap-1.5"><span className="size-3 rounded-full bg-axis" />Today</span>
        <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full border-2 border-axis" />12 months ago</span>
      </p>
      <p className="mt-1 text-note text-muted">The last column shows the change in risk points over 12 months.</p>
    </section>
  );
}
