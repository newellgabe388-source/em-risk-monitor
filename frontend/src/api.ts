import { useEffect, useState } from "react";
import { useWeights } from "./weights";
import { useLive } from "./live";

export type Num = number | null;
export type Status = "delayed" | "historical" | "stale" | "missing" | "not_connected" | "demonstration";

export interface Summary {
  iso3: string; iso_n3: string; name: string; region: string;
  /** On the chosen list of emerging markets. A market that is not has a score, but no rank and no part in an average. */
  included: boolean; class_name: string;
  score: Num; band: string | null; rank: Num; score_year_ago: Num; change_12m: Num; change_30d: Num;
  coverage: number; coverage_year_ago: number; coverage_changed: boolean;
  bounds: [number, number]; weight_range: [Num, Num]; rank_range: [Num, Num];
  categories: Record<string, Num>;
}
export interface Mover {
  iso3: string; country: string; indicator: string; name: string; short: string; unit: string; delta: number;
  value: Num; obs_date: string | null;
  value_year_ago?: Num; obs_date_year_ago?: string | null; value_before?: Num; obs_date_before?: string | null;
}
export interface Source {
  source: string; affects_scores: boolean; status: "ok" | "partial" | "failed"; errors: string | null; last_attempt: string;
  last_success: string | null; observations: number; latest_observation: string | null;
}
export interface Headline { title: string; url: string; publisher: string; topic: string; seen_at: string }
/** A risk band ends just below `max`, except the final band which includes 100. */
export interface BandDef { max: number; label: string }
export interface Factor { id: string; name: string; short: string; covers: string; weight: number; average: Num }
export interface Market extends Summary {
  currency: string; fx_moves: Record<number, Num>; trend: Num[];
  /** Where the map puts the name, relative to the middle of the country. The last two numbers are for phones. */
  map_label: [number, number, number, number];
  signals: ("level" | "rise" | "fx")[];
  main_factor: { name: string; covers: string; contribution: number } | null;
  pressure: { name: string; score: number } | null; driver: Mover | null; headline: Headline | null;
  /** A risk the score cannot see, such as a conflict the geopolitical index treats as normal. */
  score_note: string | null;
}
/** Whose list of emerging markets is in use. The first option is the default. */
export interface MarketList { id: string; name: string; short: string }
/** What one index provider calls one market, and where it says so. */
export interface ClassRow {
  id: string; provider: string; class_name: string; emerging: boolean; since: string | null; note: string | null;
  document: string; published: string; url: string;
}
/** Who supplies the daily exchange rates, for which currencies, and the currencies that nobody supplies. */
export interface FxSources { fx_sources: { name: string; url: string; currencies: string[] }[]; fx_missing: string[] }
export interface Overview {
  as_of: string; demo: boolean; summary: { title: string; text: string };
  classification: MarketList & { options: MarketList[] };
  factors: Factor[]; bands: BandDef[]; countries: Market[]; movers: Mover[]; sources: Source[];
  monitor: { scored: number; average: Num; average_band: string | null; average_year_ago: Num; average_change_12m: Num; trend: Num[]; trend_dates: string[]; highest_rise: string | null; watch_count: number;
    rise_threshold: number; fall_threshold: number; fx_end: string | null; fx_stale: boolean; fx_mover: string | null;
    fx_starts: Record<number, string | null>;
    /** Last month of the stored fund returns. Daily indexes, when shown, have their own date. */
    equity_end: string | null } & FxSources;
  refresh: { date: string | null; days: number | null };
}
export interface IndicatorRow {
  id: string; name: string; short: string; unit: string; why: string; direction: string; points: [number, number][];
  weight: number; status: Status; value: Num; score: Num; effective_weight: Num; contribution: Num;
  contribution_year_ago: Num; obs_date: string | null; source: string | null; source_series: string | null;
  source_url: string | null; published_at: string | null; retrieved_at: string | null;
}
export interface CategoryRow {
  id: string; name: string; covers: string; weight: number; effective_weight: Num; contribution: Num;
  score: Num; score_year_ago: Num; indicators: IndicatorRow[];
}
export type HistoryRow = { date: string; score: Num; coverage: number } & Record<string, Num | string>;
export interface CountryDetail {
  month_ago: string; month_movers: Mover[];
  as_of: string; year_ago: string; demo: boolean; summary: Summary; ranked: number; classes: ClassRow[]; text: string; bands: BandDef[];
  fx_note: string | null; data_note: string | null; score_note: string | null; currency: string;
  spotlight: Spotlight | null; shares: SharePanel | null;
  categories: CategoryRow[]; movers: Mover[]; history: HistoryRow[]; fx: { date: string; value: number }[]; news: Headline[];
}
/** Figures that matter for one market only. */
export interface Spotlight {
  note: string;
  items: { id: string; label: string; value: string; unit: string; text: string; date: string; source: string; url: string }[];
  chart: { title: string; note: string; source: string; url: string; points: { date: string; value: number }[] } | null;
}
/** A return for each horizon: day, month, ytd, year, three, five. In %, or in percentage points for a difference. */
export type Returns = Record<string, Num>;
/** What stands in for a share market: a fund, or an index. */
export interface Proxy { ticker: string; name: string; index: string | null; url: string }
export interface ShareRisk {
  return: Num; volatility: Num; sharpe: Num; beta: Num; drawdown: Num; peak: string; trough: string; recovered: string | null;
  var: Num; cvar: Num; tail: number; n: number;
}
interface ShareRow { proxy: Proxy; performance: Returns; excess: Returns; local: Returns | null; risk: Record<string, ShareRisk | null> }
/** `dollar` ends on the same day as `local`, the last with every exchange rate. `fx_effect` is the difference between the two. */
export interface ShareMarket extends ShareRow { iso3: string; name: string; currency: string; included: boolean; class_name: string; dollar: Returns | null; fx_effect: Returns | null }
export interface SharePanel extends ShareRow { end: string; window: { id: string; label: string }; benchmark: { ticker: string; name: string; performance: Returns } }
export interface ShareWindow {
  id: string; label: string; start: string; returns: number; dates: string[]; growth: Record<string, Num[]>; drawdown: Record<string, Num[]>;
  correlation: { codes: string[]; matrix: Num[][]; average: Num; n: number };
}
export interface EquityData {
  share_mover?: string | null;
  state: "ok"; errors: string[]; demo: boolean; classification: MarketList & { options: MarketList[] }; text: { title: string; text: string };
  /** Monthly fund returns, or daily indexes. */
  monthly: boolean; end: string; currency_end: string | null; horizons: string[]; minimum: number; confidence: number; missing: string[];
  /** Why the largest company counts for less in a fund than on its stock exchange. Monthly fund returns only. */
  limited?: string | null;
  benchmark: Proxy & { performance: Returns; risk: Record<string, ShareRisk> };
  others: (Proxy & { list: string; performance: Returns })[];
  markets: ShareMarket[]; windows: ShareWindow[];
  rolling: { size: number; unit: string; dates: string[]; average: Num[]; pairs: Record<string, Num[]> };
}
/** Without an answer there is only a state: no key, demonstration data, a failed download or nothing stored yet. */
export type EquityAnswer = EquityData | { state: "off" | "demo" | "failed" | "empty"; errors: string[] };
export interface Comparison {
  as_of: string; demo: boolean; countries: Summary[]; history: Record<string, HistoryRow[]>;
  table: { id: string; name: string; short: string; unit: string; category: string;
    cells: Record<string, { value: Num; score: Num; obs_date: string | null; status: Status }> }[];
  correlation: { months: number; minimum: number; pairs: { a: string; b: string; value: Num; n: number }[] };
}
export interface Series {
  indicator: string; name: string; unit: string;
  series: Record<string, { date: string; value: number; projection: boolean }[]>;
}
export interface Methodology {
  categories: { id: string; name: string; covers: string; weight: number; active_weight: number; indicators: {
    id: string; name: string; short: string; unit: string; weight: number; points: [number, number][]; max_age_days: number;
    direction: string; why: string; connected: boolean }[] }[];
  bands: BandDef[]; min_category_coverage: number; min_total_coverage: number;
  robustness: { spearman: Num; countries: { name: string; iso3: string; rank: Num; percentile_rank: Num }[] };
  classification: MarketList & {
    providers: (MarketList & { document: string; url: string; published: string; checked: string; emerging: number; listed: number })[];
    markets: { iso3: string; name: string; classes: ClassRow[] }[] };
  sources: Source[];
}

/** A fund request uses a JSON body to avoid putting allocations in URLs. */
export function useApi<T>(path: string | null, body?: string | null) {
  const { query } = useWeights();
  const { revision, liveRevision } = useLive();
  const version = path === "/api/global" || path?.split("?")[0] === "/api/equity/daily" ? liveRevision : revision;
  const chosen = query && path !== "/api/global" && path !== "/api/scenarios";   // neither depends on weights or lists
  const url = path && (chosen ? `${path}${path.includes("?") ? "&" : "?"}${query}` : path);
  const [state, setState] = useState<{ data?: T; error?: string; url?: string | null; sent?: string | null }>({});
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!url) return;
    const abort = new AbortController();
    // The header proves the request comes from this page: other websites cannot send it.
    fetch(url, { signal: abort.signal, method: body ? "POST" : "GET", body, cache: "no-store",
      headers: { "X-Requested-By": "em-risk-monitor", ...(body ? { "Content-Type": "application/json" } : {}) } })
      .then(async (r) => {
        const result = await r.json().catch(() => null);
        if (!r.ok) throw new Error(typeof result?.detail === "string" ? result.detail : `The server answered ${r.status}.`);
        if (result == null) throw new Error("The server returned an unreadable response.");
        if (!abort.signal.aborted) setState({ data: result as T, url, sent: body });
      })
      .catch((e: Error) => {
        if (e.name === "AbortError") return;
        setState({ error: e instanceof TypeError ? "Cannot reach the server. Is it running?" : e.message, url, sent: body });
      });
    return () => abort.abort();
  }, [url, body, attempt, version]);
  return { ...state, loading: !!url && (state.url !== url || state.sent !== body), retry: () => { setState({}); setAttempt((n) => n + 1); } };
}

export interface GlobalSeries {
  id: string; name: string; unit: string; kind: "points" | "percent"; publisher: string; url: string; value: number; date: string;
  change_3m: Num; change_12m: Num; since: string; largest_rise: { value: number; date: string } | null; history: { date: string; value: number }[];
}
export interface GlobalData { state: "ok" | "failed" | "off" | "demo"; errors: string[]; series: GlobalSeries[] }

export interface Effect { bps: Num; usd_m: Num }
/** What is analysed: the shares CalPERS disclosed, an index fund in their place, or the visitor's own weights. */
export type Mode = "calpers" | "benchmark" | "own";
/** Where the weights come from and what to know about them. The visitor's own mix has no source. */
export interface Basis {
  name: string; status: string; what: string; source: string | null; url: string | null; pages: string | null; as_of: string | null;
  size: string | null; assumptions: string[]; limits: string[];
}
/** `whole` says what 100% stands for, for use inside a sentence. */
interface Analysed { as_of: string; mode: Mode; basis: Basis; whole: string; fund_bn: Num; total: number; text: string }
/** Past swings of the mix, with a fund standing in for each market. `covered` is the part of the holdings that has one. */
export interface MixVolatility {
  value: number; undiversified: number; benchmark: number; benchmark_name: string; ticker: string; beta: number; covered: number; months: number;
  start: string; end: string; local: Num; tracking: Num; var: Effect & { loss: number }; cvar: Effect & { loss: number; months: number };
}
export interface PortfolioData extends Analysed {
  rest: number; score: Num; band: string | null; scored_share: number; bounds: [Num, Num];
  equal_weight_score: Num; hhi: number; effective_countries: number; held: number; top3_share: number;
  fx: Effect & FxSources & { covered_weight: number; covered_share: number; start: string | null; end: string | null; stale: boolean };
  countries: { iso3: string; name: string; region: string; weight: number; share: number; score: Num; band: string | null;
    currency: string; fx_move: Num; fx_effect: Effect;
    contribution: Num; risk_share: Num; coverage: number; volatility: Num; volatility_share: Num;
    /** The market's part of the money that has a score, or a fund: what `risk_share` and `volatility_share` are compared with. */
    score_money: Num; volatility_money: Num }[];
  /** Markets that this monitor does not cover, added up, with the shares that could not be placed in a country, if there are any. */
  others: { names: string[]; unplaced: boolean; weight: number; share: number } | null;
  volatility: MixVolatility | null;
  regions: { region: string; weight: number; share: number }[];
  categories: { id: string; name: string; score: Num; scored_share: number }[];
}
export interface Scenario extends Effect {
  id: string; name: string; kind: string; basis: "measured" | "assumed" | "mixed"; treats: string; question: string; note: string | null; driver: string;
  params: { id: string; label: string; unit: string; value: number; default: number; min: number; max: number }[];
  impact: Num; low: Num; high: Num; has_range: boolean; estimated_share: number;
  countries: { iso3: string; name: string; weight: number; driver: Num; driver_date: string | null; months: number | null;
    impact: Num; low: Num; high: Num; contribution: Num }[];
}
/** `skipped` are the tests that do not fit these holdings. */
export interface ScenarioData extends Analysed { scenarios: Scenario[]; skipped: string[] }

/** One part of CalPERS' shares: value in US$ million, and its share in % beside the share in an index fund. */
export interface Part { name: string; value: number; share: number; fund: Num; names: string[] }
interface Paper { as_of: string; title: string; url: string; page: number }
interface Money { names: string[]; shares: number; forwards: number; net: number }
interface Returned { name: string; one: Num; three: Num; five: Num; ten: Num }
export interface Disclosed {
  basis: Basis; text: string; value: number; share: number; securities: number; companies: number; top: number; effective: number;
  sources_of_risk: { label: string; value: string; text: string }[];
  fund: { ticker: string; name: string; date: string; url: string };
  countries: (Part & { label: string; covered: boolean })[]; sectors: Part[]; largest: (Part & { country: string; sector: string })[];
  quality: { how: string; value: number; share: number; securities: number }[]; list: { value: number; securities: number };
  currencies: Paper & { rows: (Money & { places: string[] })[]; total: Money; note: string };
  portfolios: Paper & { rows: (Returned & { value: number })[]; total: number; note: string; benchmark: Omit<Returned, "name">; funds: (Returned & { ticker: string; list: string })[] };
}

export interface Fact { id: string; kind: "score" | "indicator" | "gap" | "exposure" | "shares" | "news"; text: string; source: string; date: string | null; url: string | null }
export interface AiBriefing {
  sections: { id: string; title: string; items: { text: string; facts: string[] }[] }[];
  removed: string[]; model: string; generated_at: string;
}
export interface BriefingData { as_of: string; demo: boolean; name: string; facts: Fact[]; ai: { available: boolean; model: string }; briefing: AiBriefing | null }
