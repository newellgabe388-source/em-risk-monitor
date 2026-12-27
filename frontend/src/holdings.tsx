import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { Basis, Mode, Num } from "./api";
import { day, fmt } from "./ui";

/** Hypothetical weights as typed, in % of the whole fund. */
export type Draft = Record<string, string>;
interface Saved { weights: Draft; fund: string }
const MODE = "portfolio-mode", WEIGHTS = "portfolio-weights", FUND = "hypothetical-fund-bn", INDEX = "index-fund-bn";

const read = (key: string) => { try { return localStorage.getItem(key); } catch { return null; } };
const write = (key: string, value: string | null) => {
  try { value == null ? localStorage.removeItem(key) : localStorage.setItem(key, value); } catch { /* Storage may be disabled. */ }
};

function stored(): Saved | null {
  try {
    const weights = JSON.parse(read(WEIGHTS) ?? "null"), fund = read(FUND);
    if (weights == null && fund == null) return null;
    const valid = weights && typeof weights === "object" && Object.values(weights).every((v) => typeof v === "string");
    return { weights: valid ? weights : {}, fund: fund ?? "" };
  } catch { return null; }
}

/** What to analyse, with its status. The status is part of the name everywhere, so an estimate is never taken for a holding. */
const MODES: [Mode, string, string][] = [
  ["calpers", "CalPERS' disclosed shares", "Actual holdings, published by CalPERS"],
  ["benchmark", "Index fund stand-in", "Estimate, not CalPERS' holdings"],
  ["own", "Your own mix", "Hypothetical"]];

/** What is held, and what a percentage is of, for use in a sentence and above a column. */
export const WORDS: Record<Mode, { it: string; of: string }> = {
  calpers: { it: "these shares", of: "Of public equity" }, benchmark: { it: "this portfolio", of: "Of the portfolio" }, own: { it: "this mix", of: "Of the fund" } };

const parse = (s: string) => (s.trim() === "" ? 0 : Number(s));
const amountOf = (typed: string) => {
  const text = typed.trim(), bad = !!text && (!/^\d*\.?\d+$/.test(text) || Number(text) <= 0 || Number(text) > 100000);
  return { bad, amount: !text || bad ? null : Number(text) };
};

function useInputs(markets: string[]) {
  const [saved, set] = useState(stored);
  // Someone who typed a mix before there were modes keeps seeing it.
  const [mode, setM] = useState<Mode>(() => MODES.find(([id]) => id === read(MODE))?.[0] ?? (saved ? "own" : "calpers"));
  const [size, setS] = useState(() => read(INDEX) ?? "");
  // Until someone types their own numbers, their mix is a labelled example: 1% in each market of a $100 billion fund.
  const { weights: draft, fund: typed } = saved ?? { weights: Object.fromEntries(markets.map((m) => [m, "1"])), fund: "100" };
  const save = (next: Saved | null) => { set(next); write(WEIGHTS, next && JSON.stringify(next.weights)); write(FUND, next && next.fund); };
  const setMode = (next: Mode) => { setM(next); write(MODE, next); };
  const values = Object.entries(draft).map(([k, v]) => [k, parse(v)] as const);
  const bad = values.filter(([, v]) => !Number.isFinite(v) || v < 0).map(([k]) => k);
  const total = values.reduce((sum, [, v]) => sum + (Number.isFinite(v) && v > 0 ? v : 0), 0);
  const over = total > 100 + 1e-6;
  const query = bad.length || over || total <= 0 ? "" : values.filter(([, v]) => v > 0).map(([k, v]) => `${k}:${v}`).join(",");
  const setDraft = (weights: Draft) => save({ weights, fund: typed });
  /** Rescale to 100%, keeping two decimals; the largest weight absorbs the rounding. */
  const scale = () => {
    const held = values.filter(([, v]) => v > 0).map(([k, v]) => [k, Math.round((v / total) * 10000) / 100] as [string, number]);
    const top = held.reduce((a, b) => (b[1] > a[1] ? b : a));
    top[1] = Math.round((top[1] + 100 - held.reduce((s, [, v]) => s + v, 0)) * 100) / 100;
    setDraft(Object.fromEntries(held.map(([k, v]) => [k, String(v)])));
  };
  const own = mode === "own", fund = own ? typed : size, { bad: badFund, amount } = amountOf(fund);
  const setFund = (v: string) => { if (own) save({ weights: draft, fund: v }); else { setS(v); write(INDEX, v || null); } };
  /** The body of a request for results, or null while there is nothing valid to ask about. */
  const request = (extra = {}) => own ? query ? JSON.stringify({ mode, holdings: query, fund_bn: amount, ...extra }) : null
    : JSON.stringify({ mode, ...(mode === "benchmark" ? { fund_bn: amount } : {}), ...extra });
  return { mode, setMode, draft, fund, bad, badFund, total, over, amount, request, example: !saved, setDraft, setFund, scale,
    useExample: () => save(null), clear: () => save({ weights: {}, fund: "" }) };
}

const Context = createContext<ReturnType<typeof useInputs>>(null!);
/** One choice of what to analyse, shared by the overview, portfolio and scenario pages and kept in this browser. */
export const useHoldings = () => useContext(Context);
export function HoldingsProvider({ markets, children }: { markets: string[]; children: ReactNode }) {
  return <Context value={useInputs(markets)}>{children}</Context>;
}

/** Waits for a pause in typing. The first value, and an empty one, count at once. */
export function useDebounced(value: string | null, ms = 300) {
  const [settled, set] = useState(value);
  useEffect(() => { const t = setTimeout(() => set(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return value && (settled ?? value);
}

/** Millions of dollars as people say them: −$2.56 billion, +$19 million. */
export function money(millions: Num, plus = true) {
  if (millions == null) return "–";
  const size = Math.abs(millions), sign = millions < 0 ? "−" : millions > 0 && plus ? "+" : "";
  return size >= 1000 ? `${sign}$${fmt(size / 1000, 2)} billion` : `${sign}$${fmt(size, size >= 10 ? 0 : 1)} million`;
}

/** Three cards to choose what to analyse. */
export function Modes() {
  const { mode, setMode } = useHoldings();
  return <fieldset className="grid gap-3 sm:grid-cols-3 print:hidden"><legend className="sr-only">What to analyse</legend>
    {MODES.map(([id, name, status]) => <label key={id} className={`flex cursor-pointer items-start gap-3 rounded-[10px] border bg-panel px-4 py-3 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent ${mode === id ? "border-accent shadow-[inset_0_0_0_1px_var(--color-accent)]" : "border-line hover:border-axis"}`}>
      <input type="radio" name="mode" className="sr-only" checked={mode === id} onChange={() => setMode(id)} />
      <span aria-hidden className={`mt-1 grid size-4 shrink-0 place-items-center rounded-full border ${mode === id ? "border-accent" : "border-axis"}`}>{mode === id && <span className="size-2 rounded-full bg-accent" />}</span>
      <span><span className="block font-semibold">{name}</span><span className="block text-note text-muted">{status}</span></span></label>)}
  </fieldset>;
}

const Source = ({ basis: b }: { basis: Basis }) => b.source && <>{b.url ? <a className="link" href={b.url} target="_blank" rel="noreferrer">{b.source}</a> : b.source}{b.pages && `, pages ${b.pages}`}</>;

/** The short version, above the results: what this is, from when and from where. */
export function BasisLine({ basis: b, children }: { basis: Basis; children?: ReactNode }) {
  return <section aria-label="What is analysed" className="surface flex flex-wrap items-start justify-between gap-x-8 gap-y-3 px-4 py-3.5 text-sm sm:px-6">
    <div className="min-w-0 flex-1 basis-96"><p><strong className="font-semibold">{b.status}.</strong> {b.what}</p>
      {b.source && <p className="mt-1 text-muted">Source: <Source basis={b} />. <Link className="link" to="/portfolio#basis">Assumptions and limits</Link></p>}</div>
    {children}
  </section>;
}

/** The full version, for the end of the page. */
export function BasisList({ basis: b }: { basis: Basis }) {
  const list = (title: string, items: string[]) => items.length > 0 && <div><dt className="font-medium">{title}</dt>
    <dd className="mt-1 text-muted"><ul className="list-disc space-y-1.5 pl-4.5">{items.map((t) => <li key={t}>{t}</li>)}</ul></dd></div>;
  return <dl className="grid gap-x-12 gap-y-5 text-sm md:grid-cols-2">
    <div><dt className="font-medium">{b.status}</dt><dd className="mt-1 text-muted">{b.what} {b.size}</dd></div>
    <div><dt className="font-medium">Source and date</dt><dd className="mt-1 text-muted"><Source basis={b} />. Holdings of {day(b.as_of)}.</dd></div>
    {list("Assumptions", b.assumptions)}{list("Limits", b.limits)}
  </dl>;
}

export function FundSize({ standard }: { standard?: Num }) {
  const { mode, fund, badFund, setFund } = useHoldings();
  if (mode === "calpers") return null;   // it has the size that CalPERS published
  return <div>
    <label className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
      <span>Fund size</span>
      <span className="text-muted">$</span><input className="field num w-24" inputMode="decimal" placeholder={mode === "benchmark" ? fmt(standard, 2) : "Optional"} value={fund}
        aria-label={`${mode === "own" ? "Hypothetical fund size" : "Size of the stand-in"} in billions of US dollars`} aria-invalid={badFund} onChange={(e) => setFund(e.target.value)} />
      <span className="text-muted">billion</span>
    </label>
    {badFund && <p className="mt-1 text-note text-warn" role="alert">Use a positive amount up to 100,000, or leave it blank.</p>}
  </div>;
}
