import { useEffect, useState } from "react";

/** Hypothetical weights as typed, in % of the whole portfolio. Kept in this browser. */
export type Draft = Record<string, string>;
const KEY = "portfolio-weights";

function stored(): Draft {
  try {
    const d = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return d && typeof d === "object" && Object.values(d).every((v) => typeof v === "string") ? d : {};
  } catch { return {}; }
}

const parse = (s: string) => (s.trim() === "" ? 0 : Number(s));

export function useDebounced<T>(value: T, ms = 300): T {
  const [settled, set] = useState(value);
  useEffect(() => { const t = setTimeout(() => set(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return settled;
}

export function useHoldings() {
  const [draft, set] = useState<Draft>(stored);
  const setDraft = (d: Draft) => {
    set(d);
    try { localStorage.setItem(KEY, JSON.stringify(d)); } catch { /* private mode */ }
  };
  const values = Object.entries(draft).map(([k, v]) => [k, parse(v)] as const);
  const bad = values.filter(([, v]) => !Number.isFinite(v) || v < 0).map(([k]) => k);
  const total = values.reduce((sum, [, v]) => sum + (Number.isFinite(v) && v > 0 ? v : 0), 0);
  const over = total > 100 + 1e-6;
  const query = bad.length || over || total <= 0 ? "" : values.filter(([, v]) => v > 0).map(([k, v]) => `${k}:${v}`).join(",");
  /** Rescale to 100%, keeping two decimals; the largest weight absorbs the rounding. */
  const scale = () => {
    const held = values.filter(([, v]) => v > 0).map(([k, v]) => [k, Math.round((v / total) * 10000) / 100] as [string, number]);
    const top = held.reduce((a, b) => (b[1] > a[1] ? b : a));
    top[1] = Math.round((top[1] + 100 - held.reduce((s, [, v]) => s + v, 0)) * 100) / 100;
    setDraft(Object.fromEntries(held.map(([k, v]) => [k, String(v)])));
  };
  return { draft, setDraft, bad, total, over, query, scale };
}
