import { useEffect, useState } from "react";
import { useWeights } from "./weights";

export type Num = number | null;
export type Status = "delayed" | "historical" | "stale" | "missing" | "not_connected" | "demonstration";

export interface Summary {
  iso3: string; iso_n3: string; name: string; region: string;
  score: Num; band: string | null; rank: Num; score_year_ago: Num; change_12m: Num;
  coverage: number; coverage_year_ago: number; coverage_changed: boolean;
  bounds: [number, number]; weight_range: [Num, Num]; rank_range: [Num, Num];
  categories: Record<string, Num>;
}
export interface Mover {
  iso3: string; country: string; indicator: string; name: string; unit: string; delta: number;
  value: Num; value_year_ago: Num; obs_date: string | null; obs_date_year_ago: string | null;
}
export interface Source {
  source: string; affects_scores: boolean; status: "ok" | "partial" | "failed"; errors: string | null; last_attempt: string;
  last_success: string | null; observations: number; latest_observation: string | null;
}
export interface Headline { iso3: string; country: string; title: string; url: string; domain: string; seen_at: string }
export interface Overview {
  as_of: string; demo: boolean; countries: Summary[]; movers: Mover[]; sources: Source[]; news: Headline[];
  refresh: { date: string | null; days: number | null };
}
export interface IndicatorRow {
  id: string; name: string; unit: string; why: string; direction: string; points: [number, number][];
  weight: number; status: Status; value: Num; score: Num; effective_weight: Num; contribution: Num;
  contribution_year_ago: Num; obs_date: string | null; source: string | null; source_series: string | null;
  source_url: string | null; published_at: string | null; retrieved_at: string | null;
}
export interface CategoryRow {
  id: string; name: string; weight: number; score: Num; score_year_ago: Num; indicators: IndicatorRow[];
}
export type HistoryRow = { date: string; score: Num; coverage: number } & Record<string, Num | string>;
export interface CountryDetail {
  as_of: string; year_ago: string; demo: boolean; summary: Summary; fx_note: string | null; currency: string;
  categories: CategoryRow[]; movers: Mover[]; history: HistoryRow[]; fx: { date: string; value: number }[]; news: Headline[];
}
export interface Comparison {
  as_of: string; demo: boolean; countries: Summary[]; history: Record<string, HistoryRow[]>;
  table: { id: string; name: string; unit: string; category: string;
    cells: Record<string, { value: Num; score: Num; obs_date: string | null; status: Status }> }[];
  correlation: { months: number; minimum: number; pairs: { a: string; b: string; value: Num; n: number }[] };
}
export interface Series {
  indicator: string; name: string; unit: string;
  series: Record<string, { date: string; value: number; projection: boolean }[]>;
}
export interface Methodology {
  categories: { id: string; name: string; weight: number; active_weight: number; indicators: {
    id: string; name: string; unit: string; weight: number; points: [number, number][]; max_age_days: number;
    direction: string; why: string; connected: boolean }[] }[];
  bands: { max: number; label: string }[]; min_category_coverage: number; min_total_coverage: number;
  robustness: { spearman: Num; countries: { name: string; iso3: string; rank: Num; percentile_rank: Num }[] };
  sources: Source[];
}

/** GET an API path with the active weights applied. Keeps the old data on screen while reloading. */
export function useApi<T>(path: string | null) {
  const { query } = useWeights();
  const url = path && (query ? `${path}${path.includes("?") ? "&" : "?"}weights=${query}` : path);
  const [state, setState] = useState<{ data?: T; error?: string; url?: string | null }>({});
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!url) return;
    const abort = new AbortController();
    // The header proves the request comes from this page: other websites cannot send it.
    fetch(url, { signal: abort.signal, headers: { "X-Requested-By": "em-risk-monitor" } })
      .then(async (r) => {
        const body = await r.json().catch(() => null);
        if (!r.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `The server answered ${r.status}.`);
        setState({ data: body as T, url });
      })
      .catch((e: Error) => {
        if (e.name === "AbortError") return;
        setState({ error: e instanceof TypeError ? "Cannot reach the server. Is it running?" : e.message, url });
      });
    return () => abort.abort();
  }, [url, attempt]);
  return { ...state, loading: !!url && state.url !== url, retry: () => { setState({}); setAttempt((n) => n + 1); } };
}

export interface GlobalSeries {
  id: string; name: string; unit: string; kind: "points" | "percent"; publisher: string; url: string; value: number; date: string;
  change_3m: Num; change_12m: Num; since: string; largest_rise: { value: number; date: string } | null; history: { date: string; value: number }[];
}
export interface GlobalData { state: "ok" | "failed" | "off" | "demo"; errors: string[]; series: GlobalSeries[] }

export interface PortfolioData {
  as_of: string; total: number; rest: number; score: Num; scored_share: number; bounds: [Num, Num];
  equal_weight_score: Num; hhi: number; effective_countries: number; held: number; top3_share: number;
  countries: { iso3: string; name: string; region: string; weight: number; share: number; score: Num; band: string | null;
    contribution: Num; risk_share: Num; coverage: number }[];
  regions: { region: string; weight: number; share: number }[];
  categories: { id: string; name: string; score: Num; scored_share: number }[];
}
export interface Scenario {
  id: string; name: string; kind: string; basis: "measured" | "assumed" | "mixed"; treats: string; question: string; driver: string;
  params: { id: string; label: string; unit: string; value: number; default: number; min: number; max: number }[];
  impact: Num; low: Num; high: Num; has_range: boolean; estimated_share: number;
  countries: { iso3: string; name: string; weight: number; driver: Num; driver_date: string | null; months: number | null;
    impact: Num; low: Num; high: Num; contribution: Num }[];
}
export interface ScenarioData { as_of: string; total: number; scenarios: Scenario[] }

export interface Fact { id: string; kind: "score" | "indicator" | "gap" | "exposure" | "news"; text: string; source: string; date: string | null; url: string | null }
export interface AiBriefing {
  sections: { id: string; title: string; items: { text: string; facts: string[] }[] }[];
  removed: string[]; model: string; generated_at: string;
}
export interface BriefingData { as_of: string; demo: boolean; name: string; facts: Fact[]; ai: { available: boolean; model: string }; briefing: AiBriefing | null }
