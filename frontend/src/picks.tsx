import { useSearchParams } from "react-router-dom";

const MOST = 4;   // as many lines as stay easy to tell apart
const EMPTY = "-";

/** Up to four markets, kept in the address so that a view can be reopened. Each keeps its slot, and so its colour, until it is removed. */
export function usePicks(start: string) {
  const [params, setParams] = useSearchParams();
  const slots = (params.get("c") ?? start).split(",").slice(0, MOST);
  const chosen = slots.filter((c) => c && c !== EMPTY);
  const toggle = (iso3: string) => {
    const next = [...slots], at = next.indexOf(iso3), free = next.findIndex((c) => !c || c === EMPTY);
    if (at >= 0) next[at] = EMPTY; else if (free >= 0) next[free] = iso3; else next.push(iso3);
    setParams({ c: next.join(",") }, { replace: true });
  };
  return { chosen, toggle, color: (iso3: string) => `var(--color-series-${slots.indexOf(iso3) + 1})` };
}
type Picks = ReturnType<typeof usePicks>;

export function Dot({ picks, iso3 }: { picks: Picks; iso3: string }) {
  return <span aria-hidden className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: picks.color(iso3) }} />;
}

/** One button for each market. The dot of a chosen one shows its colour in the charts. */
export function Chips({ picks, markets, legend, className = "" }: { picks: Picks; markets: { iso3: string; name: string }[]; legend: string; className?: string }) {
  return <fieldset className={`flex flex-wrap gap-2 ${className}`}><legend className="sr-only">{legend}</legend>
    {[...markets].sort((a, b) => a.name.localeCompare(b.name)).map((c) => {
      const on = picks.chosen.includes(c.iso3), full = !on && picks.chosen.length >= MOST;
      return <label key={c.iso3} title={full ? "Remove one of the four markets first" : undefined}
        className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent ${on ? "border-ink bg-panel font-medium" : "border-line bg-panel text-muted"} ${full ? "" : "cursor-pointer hover:border-axis hover:text-ink"}`}>
        <input type="checkbox" checked={on} disabled={full} onChange={() => picks.toggle(c.iso3)} className="sr-only" />
        {on ? <Dot picks={picks} iso3={c.iso3} /> : <span aria-hidden className="size-2.5 rounded-full border border-axis" />}{c.name}</label>;
    })}</fieldset>;
}
