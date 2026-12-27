"""Join stored data, configuration and scoring into the answers the API returns."""
from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from . import calpers, derive, equity, facts, headlines, mixes, monitor, portfolio, scenarios, scoring, shares, spotlight, store, summary
from .config import Country, Model, calpers as load_calpers, classifications, countries as all_countries, equity as load_equity, model as load_model, \
    news as load_news, places, scenarios as load_scenarios, scheme as load_scheme
from .providers import CONTEXT, LIVE, NEWS

DEMO_PREFIX = "DEMO"


class NotStored(Exception):
    """The answer needs data that no download has brought yet."""


def clean(x, digits: int = 2):
    """JSON-safe number: NaN becomes None."""
    if x is None or (isinstance(x, float) and math.isnan(x)) or pd.isna(x):
        return None
    return round(float(x), digits)


def iso(d) -> str | None:
    return None if d is None or pd.isna(d) else pd.Timestamp(d).date().isoformat()


def local_day(utc) -> str | None:
    """The day on this computer's clock, which also dates the scores. Stored times are in UTC."""
    return None if pd.isna(utc) else pd.Timestamp(utc).tz_localize(None).tz_localize("UTC").to_pydatetime().astimezone().date().isoformat()


@dataclass
class AsOf:
    """What was known for each country, date and indicator. Arrays are [country, date, indicator]."""
    dates: pd.DatetimeIndex
    values: np.ndarray      # NaN if missing or stale
    norm: np.ndarray
    row: np.ndarray         # index of the source row in the indicator table, -1 if none
    stale: np.ndarray


def score_dates(model: Model, today: pd.Timestamp) -> pd.DatetimeIndex:
    """Month-ends, plus the exact endpoints for the short and annual changes."""
    months = pd.date_range(model.history_start, today, freq="ME")
    return months.union([today, today - pd.Timedelta(days=30), today - pd.DateOffset(years=1)])


def as_of(ind: pd.DataFrame, model: Model, countries: list[Country], dates: pd.DatetimeIndex) -> AsOf:
    shape = (len(countries), len(dates), len(model.indicators))
    values, row = np.full(shape, np.nan), np.full(shape, -1)
    norm, stale = np.full(shape, np.nan), np.zeros(shape, bool)
    groups = {k: g.sort_values("obs_date") for k, g in ind.groupby(["country", "indicator"])}
    when = dates.values.astype("datetime64[D]")
    for c, country in enumerate(countries):
        for i, indicator in enumerate(model.indicators):
            g = groups.get((country.iso3, indicator.id))
            if g is None:
                continue
            obs_dates = g["obs_date"].values.astype("datetime64[D]")
            pos = np.searchsorted(obs_dates, when, side="right") - 1
            found = pos >= 0
            age = (when - obs_dates[np.maximum(pos, 0)]).astype(int)
            fresh = found & (age <= indicator.max_age_days)
            row[c, :, i] = np.where(found, g.index.values[np.maximum(pos, 0)], -1)
            stale[c, :, i] = found & ~fresh
            values[c, :, i] = np.where(fresh, g["value"].values[np.maximum(pos, 0)], np.nan)
            norm[c, :, i] = scoring.normalise(values[c, :, i], indicator.points)
    return AsOf(dates, values, norm, row, stale)


@dataclass
class Service:
    """One loaded database. Rebuilt when the file changes."""
    obs: pd.DataFrame
    log: pd.DataFrame
    today: pd.Timestamp
    news: pd.DataFrame | None = None
    model: Model = field(default_factory=load_model)
    countries: list[Country] = field(default_factory=all_countries)

    def __post_init__(self):
        self.today = pd.Timestamp(self.today).normalize()
        self.ind = derive.indicators(self.obs, {i.id for i in self.model.indicators})
        self.panel = as_of(self.ind, self.model, self.countries, score_dates(self.model, self.today))
        self.now = self.panel.dates.get_loc(self.today)
        self.year_ago = self.panel.dates.get_loc(self.today - pd.DateOffset(years=1))
        self.month_ago = self.panel.dates.get_loc(self.today - pd.Timedelta(days=30))
        self.fx = monitor.currencies(self.obs, [c.iso3 for c in self.countries], self.today)
        if self.news is not None:
            self.news = headlines.ranked(self.news, headlines.Rules(load_news()), self.today)
        self._cache: dict[tuple, dict] = {}
        self._lock = threading.Lock()
        self._measured: list[dict] | None = None
        self._share_levels: pd.DataFrame | None = None
        self._shares: dict[str, dict] = {}

    # ---- scoring ---------------------------------------------------------------------------

    def weights(self, override: dict[str, float] | None) -> np.ndarray:
        if not override:
            return self.model.category_weights
        w = np.array([override.get(c.id, 0.0) for c in self.model.categories], float)
        return w / w.sum()

    def included(self, scheme: str | None) -> np.ndarray:
        """Which countries the chosen index provider calls emerging. Only these are averaged, ranked and flagged."""
        chosen = load_scheme(scheme)
        return np.array([chosen.emerging(c.iso3) for c in self.countries], bool)

    def scored(self, override: dict[str, float] | None, scheme: str | None = None) -> dict:
        """Score every country on every date, once per weight set and classification."""
        with self._lock:
            return self._scored(override, scheme)

    def _scored(self, override: dict[str, float] | None, scheme: str | None) -> dict:
        w = self.weights(override)
        chosen = load_scheme(scheme)
        key = (chosen.id, *w)
        if key in self._cache:
            return self._cache[key]
        m, norm = self.model, self.panel.norm
        C, T, I = norm.shape
        args = (m.category_index, m.indicator_weights, w, m.min_category_coverage, m.min_total_coverage)
        r = scoring.score(norm.reshape(C * T, I), *args)
        latest = norm[:, self.now, :]
        # A market's score never depends on the classification. What does: who it is ranked and compared with.
        inside = self.included(scheme)
        peers = np.where(inside[:, None], latest, np.nan)
        alt = scoring.score(scoring.percentile_normalise(peers), *args).score
        out = {
            "weights": w, "scheme": chosen, "inside": inside,
            "score": r.score.reshape(C, T), "categories": r.categories.reshape(C, T, -1),
            "contrib": r.contributions.reshape(C, T, I), "effective": r.effective_weights.reshape(C, T, I),
            "coverage": r.coverage.reshape(C, T), "low": r.low.reshape(C, T), "high": r.high.reshape(C, T),
            "sens": scoring.weight_sensitivity(latest, *args, ranked=inside),
            "alt": alt,
        }
        out["rank"] = scoring.ranks(np.where(inside, out["score"][:, self.now], np.nan))
        # Group the points actually counted today, before rounding. NaN stays NaN for unscored countries.
        membership = np.eye(len(m.categories))[m.category_index]
        out["factor_points"] = out["contrib"][:, self.now] @ membership
        out["factor_weights"] = out["effective"][:, self.now] @ membership
        out["change_30d"] = monitor.score_moves(out["score"], out["effective"], self.now, self.month_ago)
        if len(self._cache) >= 32:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = out
        return out

    # ---- pieces ----------------------------------------------------------------------------

    def main_factor(self, c: int, s: dict) -> dict | None:
        """The largest contribution to the level can differ from the highest factor score."""
        points = s["factor_points"][c]
        j = int(np.argmax(points))
        contribution = clean(points[j], 1)
        if not contribution:
            return None
        cat = self.model.categories[j]
        return {"name": cat.name, "covers": cat.covers, "contribution": contribution}

    def summary(self, c: int, s: dict) -> dict:
        t, t0 = self.now, self.year_ago
        country, score = self.countries[c], clean(s["score"][c, t], 1)
        before = clean(s["score"][c, t0], 1)
        cover = s["coverage"][c]
        return {
            "iso3": country.iso3, "iso_n3": country.iso_n3, "name": country.name, "region": country.region,
            "included": bool(s["inside"][c]), "class_name": s["scheme"].markets[country.iso3].name,
            "score": score, "band": self.model.band(score), "rank": clean(s["rank"][c], 0),
            "score_year_ago": before,
            "change_30d": clean(s["change_30d"][c], 1),
            "change_12m": None if score is None or before is None
            else clean(s["score"][c, t] - s["score"][c, t0], 1),
            "coverage": clean(cover[t], 3), "coverage_year_ago": clean(cover[t0], 3),
            "coverage_changed": self.coverage_changed(c, s),
            "bounds": [clean(s["low"][c, t], 1), clean(s["high"][c, t], 1)],
            "weight_range": [clean(s["sens"]["score_low"][c], 1), clean(s["sens"]["score_high"][c], 1)],
            "rank_range": [clean(s["sens"]["rank_low"][c], 0), clean(s["sens"]["rank_high"][c], 0)],
            "categories": {k.id: clean(s["categories"][c, t, j], 1) for j, k in enumerate(self.model.categories)},
        }

    def coverage_changed(self, c: int, s: dict) -> bool:
        return bool(((s["effective"][c, self.now] > 0) != (s["effective"][c, self.year_ago] > 0)).any())

    def status(self, c: int, t: int, i: int) -> str:
        """delayed | historical | stale | missing | not_connected | demonstration"""
        if not self.model.indicators[i].connected:
            return "not_connected"
        r = self.panel.row[c, t, i]
        if r < 0:
            return "missing"
        if self.panel.stale[c, t, i]:
            return "stale"
        rec = self.ind.loc[r]
        if rec["source"].startswith(DEMO_PREFIX):
            return "demonstration"
        return "historical" if rec["freq"] == "A" else "delayed"

    def movers(self, s: dict, c: int | None = None, limit: int = 8, short: bool = False) -> list[dict]:
        """Indicators whose contribution to the score changed most over 12 months or 30 days.

        Across countries (c is None), use the markets on the chosen list and skip any whose set of usable
        indicators changed: its contributions moved partly because data arrived or expired."""
        t, t0 = self.now, self.month_ago if short else self.year_ago
        rows = []
        for k in (np.flatnonzero(s["inside"]) if c is None else [c]):
            if np.isnan(s["score"][k, t]) or np.isnan(s["score"][k, t0]):
                continue
            if short and np.isnan(s["change_30d"][k]):
                continue
            if not short and c is None and self.coverage_changed(k, s):
                continue
            delta = s["contrib"][k, t] - s["contrib"][k, t0]
            for i, d in enumerate(delta):
                if abs(d) < 0.05:
                    continue
                ind = self.model.indicators[i]
                rows.append({
                    "iso3": self.countries[k].iso3, "country": self.countries[k].name,
                    "indicator": ind.id, "name": ind.name, "short": ind.short, "unit": ind.unit, "delta": clean(d, 2),
                    "value": clean(self.panel.values[k, t, i]), "obs_date": self.obs_date(k, t, i),
                    "value_before" if short else "value_year_ago": clean(self.panel.values[k, t0, i]),
                    "obs_date_before" if short else "obs_date_year_ago": self.obs_date(k, t0, i),
                })
        return sorted(rows, key=lambda r: -abs(r["delta"]))[:limit]

    def obs_date(self, c: int, t: int, i: int) -> str | None:
        r = self.panel.row[c, t, i]
        return iso(self.ind.loc[r, "obs_date"]) if r >= 0 else None

    def sources(self) -> list[dict]:
        out = []
        for source, g in self.log.groupby("source", sort=True):
            g = g.sort_values("run_at", ascending=False)
            good = g[g["status"] != "failed"]
            is_news = source == NEWS.NAME
            stored = self.obs[self.obs["source"] == source]
            count = len(stored) if not is_news else 0 if self.news is None else len(self.news)
            newest = stored.loc[~stored["is_projection"], "obs_date"].max() if not is_news \
                else self.news["seen_at"].max() if count else None
            out.append({
                "source": source, "affects_scores": source not in CONTEXT,
                "status": g.iloc[0]["status"], "errors": g.iloc[0]["errors"] or None,
                "last_attempt": g.iloc[0]["run_at"].isoformat() + "Z",
                "last_success": good.iloc[0]["run_at"].isoformat() + "Z" if len(good) else None,
                "observations": count, "latest_observation": local_day(newest) if is_news else iso(newest),
            })
        return out

    def last_refresh(self) -> dict:
        """When scored data was last downloaded. Scores carry today's date even if the data is old."""
        good = self.log[(self.log["status"] != "failed") & ~self.log["source"].isin(CONTEXT)]
        if good.empty:
            return {"date": None, "days": None}
        day = local_day(good["run_at"].max())
        return {"date": day, "days": max((self.today - pd.Timestamp(day)).days, 0)}

    def headlines(self, iso3: str, limit: int = 10) -> list[dict]:
        """Recent headlines naming one country, each story once, most relevant first: see headlines.ranked."""
        if self.news is None or self.news.empty:
            return []
        rows = self.news[self.news["country"] == iso3].head(limit * 10)
        rows = rows[headlines.distinct(rows["title"])].head(limit)
        return [self._headline(r) for r in rows.itertuples()]

    def featured_headline(self, iso3: str) -> dict | None:
        """One headline for the Overview: prefer markets, money, debt, trade or the economy."""
        if self.news is None or self.news.empty:
            return None
        rows = self.news[self.news["country"] == iso3]
        rows = rows[headlines.distinct(rows["title"])]
        row = headlines.featured(rows)
        return None if row is None else self._headline(row)

    def _headline(self, row) -> dict:
        sites, factors = load_news()["publishers"], {c.id: c.short for c in self.model.categories}
        return {"title": row.title, "url": row.url, "publisher": sites[row.domain], "topic": factors[row.topic],
                "seen_at": f"{row.seen_at.isoformat()}Z"}

    def is_demo(self) -> bool:
        return bool(self.obs["source"].str.startswith(DEMO_PREFIX).any())

    # ---- API answers -----------------------------------------------------------------------

    def overview(self, override=None, scheme: str | None = None) -> dict:
        s = self.scored(override, scheme)
        rows = [self.summary(c, s) for c in range(len(self.countries))]
        # Last twelve completed month ends and today, with no interpolation across gaps.
        dates = self.panel.dates
        recent = np.flatnonzero(dates.is_month_end | (dates == self.today))[-13:]
        history = s["score"][:, recent]
        average = monitor.average_history(history[s["inside"]])
        before, now = monitor.average_history(s["score"][s["inside"]][:, [self.year_ago, self.now]])
        for k, row in enumerate(rows):
            fx = {n: clean(v[k]) for n, v in self.fx["returns"].items()}
            factors = [{"name": c.short, "score": row["categories"][c.id]} for c in self.model.categories]
            row.update(currency=self.countries[k].currency, map_label=self.countries[k].map_label, fx_moves=fx, trend=[clean(v, 1) for v in history[k]],
                       signals=monitor.signals(row["band"], s["change_30d"][k], self.fx["returns"][5][k]),
                       pressure=summary.pressure(factors), main_factor=self.main_factor(k, s),
                       driver=summary.leading(self.movers(s, k, limit=20), row["change_12m"]),
                       score_note=self.countries[k].score_note,
                       headline=self.featured_headline(row["iso3"]))
        rows.sort(key=lambda r: (not r["included"], r["rank"] is None, r["rank"] or 0, r["name"]))
        listed = [r for r in rows if r["included"]]
        rises = [r for r in listed if (r["change_30d"] or 0) > 0]
        top_rise = max(rises, key=lambda r: r["change_30d"])["iso3"] if rises else None
        stats = {"scored": sum(r["score"] is not None for r in listed), "average_band": self.model.band(clean(now, 1)),
                 "average": clean(now, 1), "average_year_ago": clean(before, 1), "average_change_12m": clean(now - before, 1),
                 "trend": [clean(v, 1) for v in average], "trend_dates": [iso(dates[i]) for i in recent],
                 "highest_rise": top_rise, "watch_count": sum(bool(r["signals"]) for r in listed),
                 "rise_threshold": monitor.SCORE_RISE, "fall_threshold": monitor.FX_FALL,
                 "fx_end": iso(self.fx["end"]), "fx_stale": self.fx["stale"],
                 "fx_mover": monitor.largest_move({r["iso3"]: r["fx_moves"][1] for r in listed}),
                 "fx_starts": {n: iso(d) for n, d in self.fx["starts"].items()},
                 "equity_end": (page["end"] if (page := self.equity(s["scheme"].id)).get("state") == "ok" else None),
                 **self.fx_sources()}
        return {"as_of": iso(self.today), "demo": self.is_demo(), "custom_weights": bool(override),
                "summary": summary.overview(listed, stats["average"], stats["average_change_12m"]),
                "classification": self.lists(s["scheme"]),
                "factors": self.factors(s), "bands": self.model.bands,
                "countries": rows, "monitor": stats, "movers": self.movers(s), "sources": self.sources(),
                "refresh": self.last_refresh()}

    def fx_sources(self) -> dict:
        """Who supplies the daily exchange rates, for which currencies, and which currencies nobody supplies."""
        currency = {c.iso3: c.currency for c in self.countries}
        rows = [{"name": x["name"], "url": x["url"], "currencies": [currency[c] for c in x["countries"]]} for x in self.fx["sources"]]
        return {"fx_sources": rows, "fx_missing": [v for v in currency.values() if not any(v in r["currencies"] for r in rows)]}

    def factors(self, s: dict) -> list[dict]:
        """The six risk factors, with their average over the listed markets that have a score for them."""
        now = s["categories"][s["inside"], self.now]
        return [{"id": c.id, "name": c.name, "short": c.short, "covers": c.covers, "weight": clean(s["weights"][j], 4),
                 "average": clean(np.nanmean(now[:, j]), 1) if np.isfinite(now[:, j]).any() else None}
                for j, c in enumerate(self.model.categories)]

    @staticmethod
    def lists(scheme) -> dict:
        """The list of emerging markets in use, and the ones to choose from. The first is the default."""
        one = lambda x: {"id": x.id, "name": x.name, "short": x.short}
        return {**one(scheme), "options": [one(x) for x in classifications().values()]}

    @staticmethod
    def classes(iso3: str) -> list[dict]:
        """What each index provider calls one market, with the document that says so."""
        return [{"id": x.id, "provider": x.name, "class_name": m.name, "emerging": m.emerging, "since": m.since, "note": m.note,
                 "document": x.document, "published": x.published, "url": m.url or x.url}
                for x in classifications().values() for m in [x.markets[iso3]]]

    def country(self, iso3: str, override=None, scheme: str | None = None) -> dict:
        c = next(k for k, x in enumerate(self.countries) if x.iso3 == iso3)
        s, t, t0, m = self.scored(override, scheme), self.now, self.year_ago, self.model
        row, movers = self.summary(c, s), self.movers(s, c, limit=20)
        month_movers = self.movers(s, c, limit=20, short=True)
        categories = []
        for j, cat in enumerate(m.categories):
            items = []
            for i, ind in enumerate(m.indicators):
                if ind.category != cat.id:
                    continue
                r = self.panel.row[c, t, i]
                rec = self.ind.loc[r] if r >= 0 else None
                items.append({
                    "id": ind.id, "name": ind.name, "short": ind.short, "unit": ind.unit, "why": ind.why,
                    "direction": ind.direction,
                    "points": ind.points, "weight": ind.weight, "status": self.status(c, t, i),
                    # A stale value is still shown, but its score is None: it was not used.
                    "value": clean(rec["value"]) if rec is not None else None,
                    "score": clean(self.panel.norm[c, t, i], 1),
                    "effective_weight": clean(s["effective"][c, t, i], 4),
                    "contribution": clean(s["contrib"][c, t, i], 2),
                    "contribution_year_ago": clean(s["contrib"][c, t0, i], 2),
                    "obs_date": iso(rec["obs_date"]) if rec is not None else None,
                    "source": rec["source"] if rec is not None else None,
                    "source_series": rec["source_series"] if rec is not None else None,
                    "source_url": rec["source_url"] if rec is not None else None,
                    "published_at": iso(rec["published_at"]) if rec is not None else None,
                    "retrieved_at": iso(rec["retrieved_at"]) if rec is not None else None,
                })
            categories.append({"id": cat.id, "name": cat.name, "covers": cat.covers, "weight": clean(s["weights"][j], 4),
                               "effective_weight": clean(s["factor_weights"][c, j], 4) if row["score"] is not None else None,
                               "contribution": clean(s["factor_points"][c, j], 1),
                               "score": clean(s["categories"][c, t, j], 1),
                               "score_year_ago": clean(s["categories"][c, t0, j], 1), "indicators": items})
        ranked = int(np.isfinite(s["rank"]).sum())
        text = summary.country(row, self.main_factor(c, s), summary.leading(month_movers, row["change_30d"]), ranked, s["scheme"].name)
        return {"as_of": iso(self.today), "year_ago": iso(self.panel.dates[t0]), "demo": self.is_demo(),
                "summary": row, "ranked": ranked, "classes": self.classes(iso3),
                "text": text, "bands": m.bands, "fx_note": self.countries[c].fx_note, "data_note": self.countries[c].data_note,
                "score_note": self.countries[c].score_note, "spotlight": self.spotlight(iso3), "shares": self.share_panel(iso3, s["scheme"].id),
                "currency": self.countries[c].currency, "categories": categories,
                "movers": movers, "history": self.history(c, s),
                "month_ago": iso(self.panel.dates[self.month_ago]), "month_movers": month_movers,
                "fx": self.fx_index(iso3),
                "news": sorted(self.headlines(iso3), key=lambda n: n["seen_at"], reverse=True)}

    def spotlight(self, iso3: str) -> dict | None:
        """Figures that matter for this market only."""
        if iso3 not in spotlight.MARKETS:
            return None
        own = self.obs[(self.obs["country"] == iso3) & ~self.obs["is_projection"].astype(bool) & (self.obs["obs_date"] <= self.today)]
        made = self.ind[(self.ind["country"] == iso3) & (self.ind["obs_date"] <= self.today)]
        tables = {k: g.set_index("obs_date").sort_index() for k, g in made.groupby("indicator")}
        tables |= {k: g.set_index("obs_date").sort_index() for k, g in own.groupby("series")}
        d = load_calpers()
        held = [{**x, "source": f"CalPERS, {d['documents'][x['document']]['title']}, page {x['page']}", "url": d["documents"][x["document"]]["url"]}
                for x in d["largest"]]
        return spotlight.build(iso3, tables, held)

    # ---- share markets ---------------------------------------------------------------------

    def share_levels(self) -> pd.DataFrame:
        """Value of 100 dollars put into each fund, by month, with dividends reinvested."""
        if self._share_levels is None:
            rows = self.obs[self.obs["series"] == "fund_return"]
            self._share_levels = shares.levels_from_returns(rows.pivot(index="obs_date", columns="country", values="value"))
        return self._share_levels

    def per_usd(self, codes: list[str]) -> pd.DataFrame:
        rows = self.obs[(self.obs["series"] == "fx_usd") & self.obs["country"].isin(codes) & (self.obs["obs_date"] <= self.today)]
        return rows.pivot(index="obs_date", columns="country", values="value").sort_index()

    def cash_yield(self) -> pd.Series:
        """Three-month US Treasury yield, % a year."""
        return self.obs[self.obs["series"] == "tbill_3m"].set_index("obs_date")["value"].sort_index()

    def equity(self, scheme: str | None = None) -> dict:
        """Share markets from monthly fund returns. Kept apart from the country score."""
        chosen, settings, levels = load_scheme(scheme), load_equity(), self.share_levels()
        if chosen.id not in self._shares:
            ticker = settings["benchmarks"][chosen.id]
            codes = [c.iso3 for c in self.countries if c.iso3 in settings["markets"] and c.iso3 in levels]
            if not codes or ticker not in levels or self.cash_yield().empty:
                return {"state": "empty", "errors": []}
            filed = self.obs[self.obs["series"] == "fund_return"].drop_duplicates("country", keep="last").set_index("country")

            def proxy(code: str, ticker: str) -> dict:
                fund = settings["funds"][ticker]
                return {"ticker": ticker, "name": fund["name"], "index": f"{fund['index']} Index", "url": filed["source_url"][code]}
            page = self.share_page(shares.report(
                levels[codes], levels[ticker], self.per_usd(codes), self.cash_yield(), True, [c for c in codes if chosen.emerging(c)]),
                chosen, {c: proxy(c, settings["markets"][c]) for c in codes}, proxy(ticker, ticker))
            page["others"] = [{**proxy(t, t), "list": classifications()[k].short, "performance": shares.performance(levels[t], pd.Timestamp(page["end"]), True)}
                              for k, t in settings["benchmarks"].items() if t != ticker and t in levels]
            self._shares[chosen.id] = page | {"limited": self.limited()}
        return self._shares[chosen.id]

    def limited(self) -> str | None:
        """How much smaller the company in equity.yaml is in the fund for its market than on the exchange."""
        c, name = load_equity()["company"], {x.iso3: x.name for x in self.countries}
        rows = self.obs[(self.obs["country"] == c["country"]) & self.obs["series"].isin(["company_weight", "tsmc_share"])]
        latest = rows.sort_values("obs_date").groupby("series")["value"].last()
        return summary.limited(c["name"], name[c["country"]], latest["company_weight"], latest["tsmc_share"]) if len(latest) == 2 and c["country"] in name else None

    def daily_equity(self, series: dict[str, pd.Series], errors: list[str], scheme: str | None = None) -> dict:
        """The same from daily indexes that were just fetched. Nothing is kept: see providers/fred.py."""
        chosen, settings = load_scheme(scheme), load_equity()["daily"]
        ids = {c: i for c, i in settings["markets"].items() if i in series}
        broad = settings["benchmark"]["id"]
        if not ids or broad not in series or self.cash_yield().empty:
            return {"state": "failed", "errors": errors or ["No index values were returned"]}
        link = "https://fred.stlouisfed.org/series/"
        codes = [c.iso3 for c in self.countries if c.iso3 in ids]
        name = {c.iso3: c.name for c in self.countries}
        page = self.share_page(shares.report(
            pd.DataFrame({c: series[ids[c]] for c in codes}), series[broad], self.per_usd(codes), self.cash_yield(), False,
            [c for c in codes if chosen.emerging(c)]), chosen,
            {c: {"ticker": ids[c], "name": f"Nasdaq {name[c]} total return index", "index": None, "url": link + ids[c]} for c in codes},
            {"ticker": broad, "name": f"{settings['benchmark']['name']} total return index", "index": None, "url": link + broad})
        moves = {r["iso3"]: r["performance"]["day"] for r in page["markets"] if r["included"]}
        return page | {"errors": errors, "share_mover": monitor.largest_move(moves)}

    def share_page(self, report: dict, scheme, proxies: dict[str, dict], broad: dict) -> dict:
        """Add names, classes and sources to the numbers."""
        numbers = report.pop("markets")
        rows = [{"iso3": c.iso3, "name": c.name, "currency": c.currency, "included": scheme.emerging(c.iso3),
                 "class_name": scheme.markets[c.iso3].name, "proxy": proxies[c.iso3], **numbers[c.iso3]} for c in self.countries if c.iso3 in proxies]
        benchmark = {**broad, **numbers["benchmark"]}
        return {"state": "ok", "errors": [], "demo": self.is_demo(), "classification": self.lists(scheme), "benchmark": benchmark, "others": [], "markets": rows,
                "missing": [c.name for c in self.countries if c.iso3 not in proxies],
                "text": summary.equity([r for r in rows if r["included"]], benchmark, report), **report}

    def share_panel(self, iso3: str, scheme: str) -> dict | None:
        """One market's share figures, for its own page."""
        page = self.equity(scheme)
        row = next((r for r in page.get("markets", []) if r["iso3"] == iso3), None)
        if row is None:
            return None
        window = next((w for w in page["windows"] if w["id"] == "five"), page["windows"][-1])
        return {"end": page["end"], "benchmark": {k: page["benchmark"][k] for k in ("ticker", "name", "performance")},
                "window": {k: window[k] for k in ("id", "label")},
                **{k: row[k] for k in ("proxy", "performance", "excess", "local", "risk")}}

    def facts(self, iso3: str, override=None, scheme: str | None = None) -> dict:
        """Numbered, sourced statements about one country, for the report and the AI assistant."""
        c = next(k for k, x in enumerate(self.countries) if x.iso3 == iso3)
        detail = self.country(iso3, override, scheme)
        news = [{**n, "date": local_day(n["seen_at"])} for n in detail["news"]]
        return {"as_of": detail["as_of"], "demo": detail["demo"], "name": self.countries[c].name,
                "facts": facts.build(detail, self.measured()[c], news)}

    def history(self, c: int, s: dict) -> list[dict]:
        out = []
        for t, d in enumerate(self.panel.dates):
            if t != self.now and not d.is_month_end:
                continue   # extra endpoints are only for comparisons
            row = {"date": iso(d), "score": clean(s["score"][c, t], 1), "coverage": clean(s["coverage"][c, t], 3)}
            row |= {k.id: clean(s["categories"][c, t, j], 1) for j, k in enumerate(self.model.categories)}
            out.append(row)
        first = next((k for k, r in enumerate(out) if r["score"] is not None), len(out))
        return out[first:]

    def fx_index(self, iso3: str, years: int = 5) -> list[dict]:
        """USD value of the currency, first point = 100, weekly."""
        fx = self.obs[(self.obs["country"] == iso3) & (self.obs["series"] == "fx_usd")]
        fx = fx.set_index("obs_date")["value"].sort_index()
        fx = fx[fx.index >= self.today - pd.DateOffset(years=years)]
        if fx.empty:
            return []
        usd = 1 / fx
        weekly = usd.groupby(pd.Grouper(freq="W")).tail(1)
        return [{"date": iso(d), "value": clean(v / usd.iloc[0] * 100, 2)} for d, v in weekly.items()]

    def series(self, indicator: str, codes: list[str]) -> dict:
        """History of one indicator, including projections, which are flagged and never scored."""
        ind = next(i for i in self.model.indicators if i.id == indicator)
        out = {}
        for iso3 in codes:
            g = self.ind[(self.ind["indicator"] == indicator) & (self.ind["country"] == iso3)].sort_values("obs_date")
            if len(g) and g["freq"].iloc[0] == "D":
                g = g.groupby(pd.Grouper(key="obs_date", freq="ME")).tail(1)
            points = [{"date": iso(d), "value": clean(v), "projection": False}
                      for d, v in zip(g["obs_date"], g["value"])]
            p = self.obs[(self.obs["series"] == indicator) & (self.obs["country"] == iso3)
                         & self.obs["is_projection"].astype(bool)].sort_values("obs_date")
            points += [{"date": iso(d), "value": clean(v), "projection": True}
                       for d, v in zip(p["obs_date"], p["value"])]
            out[iso3] = points
        return {"indicator": indicator, "name": ind.name, "unit": ind.unit, "series": out}

    def compare(self, codes: list[str], override=None, scheme: str | None = None) -> dict:
        s = self.scored(override, scheme)
        idx = {x.iso3: k for k, x in enumerate(self.countries)}
        table = [{
            "id": ind.id, "name": ind.name, "short": ind.short, "unit": ind.unit, "category": ind.category,
            "cells": {z: {"value": clean(self.panel.values[idx[z], self.now, i]),
                          "score": clean(self.panel.norm[idx[z], self.now, i], 1),
                          "obs_date": self.obs_date(idx[z], self.now, i),
                          "status": self.status(idx[z], self.now, i)} for z in codes},
        } for i, ind in enumerate(self.model.indicators)]
        return {"as_of": iso(self.today), "demo": self.is_demo(),
                "countries": [self.summary(idx[z], s) for z in codes],
                "history": {z: self.history(idx[z], s) for z in codes},
                "table": table, "correlation": self.fx_correlation(codes)}

    def fx_correlation(self, codes: list[str], months: int = 60, minimum: int = 24) -> dict:
        """Correlation of monthly currency returns vs USD. Pairs with too little overlap are None."""
        fx = self.obs[(self.obs["series"] == "fx_usd") & self.obs["country"].isin(codes)]
        if fx.empty:
            return {"months": months, "minimum": minimum, "pairs": []}
        wide = fx.pivot(index="obs_date", columns="country", values="value").sort_index()
        # Complete months only: a part-month return is not comparable.
        monthly = wide.resample("ME").last().loc[:self.today]
        returns = np.log(1 / monthly).diff().iloc[-months:]
        pairs = []
        for a in codes:
            for b in codes:
                if a not in returns or b not in returns:
                    pairs.append({"a": a, "b": b, "value": None, "n": 0})
                    continue
                both = returns[[a, b]].dropna() if a != b else returns[[a]].dropna()
                ok = len(both) >= minimum and both.std().min() > 0
                value = None if not ok else 1.0 if a == b else clean(both[a].corr(both[b]))
                pairs.append({"a": a, "b": b, "value": value, "n": len(both)})
        return {"months": months, "minimum": minimum, "pairs": pairs}

    def measured(self) -> list[dict]:
        """Data-based scenario inputs for each country. None where the data is not there."""
        if self._measured is None:
            raw = {k: g.set_index("obs_date")["value"].sort_index() for k, g in self.obs[
                ~self.obs["is_projection"].astype(bool) & (self.obs["obs_date"] <= self.today)
            ].groupby(["country", "series"])}
            dollar = raw.get(("USA", "usd_broad"))
            names = self.obs.drop_duplicates(["country", "series"], keep="last").set_index(["country", "series"])["source"]
            measured = []
            for c in self.countries:
                own = {s: v for (iso3, s), v in raw.items() if iso3 == c.iso3}
                fx = own.get("fx_usd")
                fuel = derive.net_fuel_exports(own, self.today)
                if fuel:
                    fuel["source"] = " and ".join(dict.fromkeys(names[c.iso3, s] for s in ("goods_exports", "gdp_usd")))
                measured.append({
                    "dollar_beta": None if fx is None or dollar is None else derive.dollar_beta(fx, dollar, self.today),
                    "worst_fall": None if fx is None else derive.worst_fall(fx),
                    "fuel_trade": fuel,
                })
            self._measured = measured
        return self._measured

    # ---- a fund ------------------------------------------------------------------------------

    def mix(self, mode: str, holdings: dict[str, float] | None = None, fund_bn: float | None = None) -> mixes.Mix:
        """What is held in one of the three modes. The first two follow FTSE's list of emerging markets, whatever list is chosen for ranks,
        because CalPERS' benchmark does."""
        if mode == "own":
            return mixes.own(holdings, fund_bn, self.countries)
        d, known = load_calpers(), {p.iso3: p for p in places().values()}
        if mode == "calpers":
            every = classifications()
            theirs = every[d["benchmark"]["list"]]
            return mixes.disclosed(d, theirs, next(x for x in every.values() if x is not theirs), self.countries, known, self.today)
        rows, (ticker, fund) = self.fund_rows(), self.broad_fund()
        if rows.empty:
            raise NotStored("The index fund's holdings are not stored yet. They are part of the next download.")
        filed = {"date": iso(rows["obs_date"].iloc[-1]), "url": rows["source_url"].iloc[-1]}
        return mixes.index_fund(rows.set_index("country")["value"].to_dict(), filed, f"{fund['name']} ({ticker})", d, fund_bn, self.countries, known)

    def fund_rows(self) -> pd.DataFrame:
        """The index fund's countries in its newest report. A country that has left the fund keeps an older row in the store."""
        rows = self.obs[self.obs["series"] == "fund_weight"]
        return rows[(rows["obs_date"] == rows["obs_date"].max()) & (rows["value"] >= 0.005)]

    @staticmethod
    def broad_fund() -> tuple[str, dict]:
        """The fund that follows the same family of indexes as CalPERS' benchmark."""
        settings = load_equity()
        ticker = settings["benchmarks"][load_calpers()["benchmark"]["list"]]
        return ticker, settings["funds"][ticker]

    def share_returns(self, months: int = 60, minimum: int = 36) -> pd.DataFrame | None:
        """Monthly returns of the last five years, as fractions, for every market and both broad funds. None without enough of them."""
        levels = self.share_levels()
        if levels.empty:
            return None
        end = min(levels[c].last_valid_index() for c in levels)
        returns = levels.loc[:end].pct_change(fill_method=None).iloc[-months:]
        return returns if len(returns) >= minimum else None

    def mix_risk(self, mix: mixes.Mix) -> dict | None:
        """How much a mix would have moved in the last five years, with a fund standing in for each market's shares. None without the data.

        Dollars and value at risk are for the part of the holdings that has a fund: `covered`."""
        returns, (ticker, fund) = self.share_returns(), self.broad_fund()
        if returns is None:
            return None
        codes = [c.iso3 for c in self.countries if c.iso3 in returns]
        held = pd.Series(mix.weights, [p.iso3 for p in mix.places])
        r = equity.portfolio_risk(held, returns[codes], equity.MONTHLY)
        if r is None:
            return None
        own, broad, weight = r["returns"], returns[ticker], r["covered"] * held.sum()   # weight: % of the whole fund that is covered
        loss, (shortfall, tail) = equity.value_at_risk(own), equity.expected_shortfall(own)
        local = equity.in_local_currency(self.share_levels()[codes], self.per_usd(codes)).pct_change(fill_method=None)
        still = equity.portfolio_risk(held, local.reindex(returns.index), equity.MONTHLY)
        other = self.fund_weights(mix.mode)
        away = None if other is None else equity.tracking(held, other, returns[codes], equity.MONTHLY)
        return {"value": shares.percent(r["volatility"]), "undiversified": shares.percent(r["undiversified"]), "benchmark": shares.percent(
                    equity.volatility(broad, equity.MONTHLY)), "benchmark_name": fund["name"], "ticker": ticker,
                "beta": shares.plain(equity.beta(own, broad)), "covered": clean(r["covered"], 4), "months": r["n"],
                "start": iso(returns.index[0]), "end": iso(returns.index[-1]),
                # Currencies are left out only if every market has a rate for the same months.
                "local": shares.percent(still["volatility"]) if still and set(still["parts"]) == set(r["parts"]) else None,
                "var": {"loss": shares.percent(loss), **portfolio.fund_impact(-loss * weight, mix.fund_bn)},
                "cvar": {"loss": shares.percent(shortfall), "months": tail, **portfolio.fund_impact(-shortfall * weight, mix.fund_bn)},
                "tracking": shares.percent(away), "parts": {k: clean(v, 4) for k, v in r["parts"].items()},
                "volatilities": {k: shares.percent(v) for k, v in r["volatilities"].items()}}

    def fund_weights(self, mode: str) -> pd.Series | None:
        """The index fund's countries to compare a mix with: those nearest to the date of CalPERS' list, or the newest."""
        if mode == "benchmark":
            return None
        if mode == "calpers":
            fund = load_calpers()["fund"]
            return fund[fund["by"] == "country"].set_index("name")["weight"]
        rows = self.fund_rows()
        return None if rows.empty else rows.set_index("country")["value"]

    def portfolio(self, mix: mixes.Mix, override=None, scheme: str | None = None) -> dict:
        s, t, w, n = self.scored(override, scheme), self.now, mix.weights, len(self.countries)
        extend = lambda x: np.append(x, np.full(len(w) - n, np.nan))   # a market outside the monitor has no score and no exchange rate
        score, fx = extend(s["score"][:, t]), extend(self.fx["returns"][5])
        p, risk = portfolio.analyse(w, score), self.mix_risk(mix)
        held, ok = [k for k in range(n) if w[k] > 0], ~np.isnan(score)
        # A part of the risk is compared with the part of the money behind it, so markets without a score or a fund count in neither.
        behind = {"score": {self.countries[k].iso3: w[k] for k in held if ok[k]},
                  "volatility": {self.countries[k].iso3: w[k] for k in held if risk and self.countries[k].iso3 in risk["parts"]}}
        money = {kind: {iso3: clean(v / sum(part.values()), 4) for iso3, v in part.items()} for kind, part in behind.items()}
        rows = [{"iso3": self.countries[k].iso3, "name": self.countries[k].name, "region": self.countries[k].region,
                 "weight": clean(w[k]), "share": clean(p.share[k], 4), "score": clean(score[k], 1),
                 "currency": self.countries[k].currency, "fx_move": clean(fx[k]),
                 "fx_effect": portfolio.fund_impact(w[k] * fx[k] / 100, mix.fund_bn),
                 "band": self.model.band(clean(score[k], 1)), "contribution": clean(p.contribution[k], 2),
                 "risk_share": clean(p.risk_share[k], 4), "coverage": clean(s["coverage"][k, t], 3),
                 "score_money": money["score"].get(self.countries[k].iso3), "volatility_money": money["volatility"].get(self.countries[k].iso3),
                 "volatility": risk and risk["volatilities"].get(self.countries[k].iso3),
                 "volatility_share": risk and risk["parts"].get(self.countries[k].iso3)} for k in held]
        others = [k for k in range(n, len(w)) if w[k] > 0]
        named = sorted((k for k in others if mix.places[k] is not mixes.OTHER), key=lambda k: -w[k])
        outside = {"names": [mix.places[k].name for k in named], "unplaced": len(named) < len(others), "weight": clean(w[others].sum()),
                   "share": clean(p.share[others].sum(), 4)} if others else None
        regions: dict[str, float] = {}
        for k in [*held, *others]:
            name = self.countries[k].region if k < n else "Markets not covered here"
            regions[name] = regions.get(name, 0) + w[k]
        categories = []
        for j, cat in enumerate(self.model.categories):
            q = portfolio.analyse(w, extend(s["categories"][:, t, j]))
            categories.append({"id": cat.id, "name": cat.name, "score": clean(q.score, 1),
                               "scored_share": clean(q.scored_share, 4)})
        listed = ok[:n] & s["inside"]
        equal = clean(score[:n][listed].mean(), 1) if listed.any() else None
        return {
            "as_of": iso(self.today), "demo": self.is_demo(), "mode": mix.mode, "basis": mix.basis, "whole": mix.whole, "fund_bn": clean(mix.fund_bn),
            "total": clean(w.sum()), "rest": clean(100 - w.sum()),
            "text": summary.portfolio(clean(p.score, 1), equal, int(listed.sum()), rows, p.scored_share, mix.mode),
            "score": clean(p.score, 1), "band": self.model.band(clean(p.score, 1)),
            "scored_share": clean(p.scored_share, 4),
            "fx": {**portfolio.currency_effect(w, fx, mix.fund_bn), "start": iso(self.fx["starts"][5]),
                   "end": iso(self.fx["end"]), "stale": self.fx["stale"], **self.fx_sources()},
            "bounds": [clean(portfolio.analyse(w, np.where(ok, extend(s[b][:, t]), np.nan)).score, 1) for b in ("low", "high")],
            "equal_weight_score": equal,
            "hhi": clean(p.hhi, 3), "effective_countries": clean(p.effective, 1), "held": len(held) + len(named),
            "top3_share": clean(p.top3, 4),
            "countries": sorted(rows, key=lambda r: (-r["weight"], -(r["score"] or 0))), "others": outside,
            "volatility": risk and {k: v for k, v in risk.items() if k not in ("parts", "volatilities")},
            "regions": [{"region": r, "weight": clean(v), "share": clean(v / w.sum(), 4)}
                        for r, v in sorted(regions.items(), key=lambda x: -x[1])],
            "categories": categories,
        }

    def disclosed(self, override=None, scheme: str | None = None) -> dict:
        """CalPERS' published shares: splits, concentration, what could hurt them, and the figures published for other dates."""
        d, mix = load_calpers(), self.mix("calpers")
        result, tests = self.portfolio(mix, override, scheme), self.scenarios(mix)
        held, whole = mixes.emerging(d, classifications()[d["benchmark"]["list"]]), mixes.public_equity(d)
        known, covered = {p.iso3: p.name for p in places().values()}, {c.iso3 for c in self.countries}
        value = float(held["value"].sum() / 1e6)
        countries = [{**r, "label": known.get(r["name"], ""), "covered": r["name"] in covered, "names": [known.get(n, n) for n in r["names"]]}
                     for r in calpers.split(held, "country", d["fund"], least=0.5)]
        sectors, companies = calpers.split(held, "sector", d["fund"]), calpers.split(held, "company", d["fund"])[:calpers.TOP]
        first = held.sort_values("value", ascending=False).drop_duplicates("company").set_index("company")
        companies = [{**r, "country": known[first.at[r["name"], "country"]], "sector": first.at[r["name"], "sector"]} for r in companies]
        money = calpers.currencies(d["currencies"], {c for c, iso3 in d["currency_of"].items() if classifications()[d["benchmark"]["list"]].emerging(iso3)})
        of = lambda c: known[d["currency_of"][c]]
        risky = max((c for c in result["countries"] if c["volatility_share"]), key=lambda c: c["volatility_share"], default=None)
        funds = result["volatility"] and {"name": risky["name"], "part": risky["volatility_share"], "money": risky["volatility_money"],
                                          "months": result["volatility"]["months"]}
        paper = lambda x: {"title": d["documents"][x["document"]]["title"], "url": d["documents"][x["document"]]["url"], "page": x["page"]}
        four, rounded = d["portfolios"], lambda rows: [{k: clean(v) if isinstance(v, float) else v for k, v in r.items()} for r in rows]
        return {
            "as_of": iso(self.today), "demo": self.is_demo(), "basis": mix.basis, "value": clean(value), "share": clean(mix.weights.sum()),
            "securities": len(held), **{k: clean(v) if k != "companies" else v for k, v in calpers.concentration(held).items()},
            "text": f"{summary.disclosed(value, mix.weights.sum(), d['list']['as_of'], countries)} {result['text']}",
            "sources_of_risk": summary.sources_of_risk(countries, companies[0], sectors, funds, tests["scenarios"], mix.whole, money["total"], d["currencies"]["as_of"]),
            "fund": d["fund_source"], "countries": rounded(countries), "sectors": rounded(sectors), "largest": rounded(companies),
            "quality": rounded(calpers.quality(d["holdings"])), "list": {"value": clean(d["holdings"]["value"].sum() / 1e6), "securities": len(d["holdings"])},
            "currencies": {"as_of": d["currencies"]["as_of"], "note": d["currencies"]["note"], **paper(d["currencies"]), "total": rounded([money["total"]])[0],
                           "rows": [{**r, "places": [of(c) for c in r["names"]]} for r in rounded(money["rows"])]},
            "portfolios": {"as_of": four["as_of"], **paper(four), "rows": four["rows"], "total": clean(sum(r["value"] for r in four["rows"])),
                           "benchmark": four["benchmark"], "note": four["note"], "funds": self.stand_ins(four["as_of"])},
        }

    def stand_ins(self, day: str) -> list[dict]:
        """How the broad funds did up to a date, to see which of them comes close to a benchmark that is not published."""
        levels, settings, out = self.share_levels(), load_equity(), []
        for name, ticker in settings["benchmarks"].items():
            if ticker in levels:
                done = shares.performance(levels[ticker], pd.Timestamp(day), True)
                out.append({"name": settings["funds"][ticker]["name"], "ticker": ticker, "list": classifications()[name].short,
                            **{k: done[v] for k, v in (("one", "year"), ("three", "three"), ("five", "five"))}, "ten": None})
        return out

    def scenario_inputs(self, spec: dict) -> tuple[str, list[dict | None]]:
        """The figure that a test needs for each covered market, and its name."""
        kind, codes = spec["kind"], [c.iso3 for c in self.countries]
        if kind == "tilted":   # category scores do not depend on the visitor's category weights
            j = next(j for j, c in enumerate(self.model.categories) if c.id == spec["category"])
            now = self.scored(None)["categories"][:, self.now, j]
            return f"{self.model.categories[j].name} score", [None if np.isnan(v) else {"value": float(v)} for v in now]
        if kind == "replay":
            levels, days = self.share_levels(), [pd.Timestamp(spec[k]) for k in ("start", "end")]
            moves = levels.loc[days[1]] / levels.loc[days[0]] * 100 - 100 if set(days) <= set(levels.index) else pd.Series(dtype=float)
            return "Return in that time, %", [{"value": float(moves[c])} if np.isfinite(moves.get(c, np.nan)) else None for c in codes]
        if kind in ("share_beta", "spillover"):
            returns, of = self.share_returns(), self.broad_fund()[0] if kind == "share_beta" else spec["market"]
            name = "Beta to emerging markets" if kind == "share_beta" else f"% move when {next(c.name for c in self.countries if c.iso3 == of)} moves 1%"
            usable = [] if returns is None or of not in returns else [c for c in codes if c in returns and returns[[c, of]].notna().all(axis=None)]
            return name, [derive.fit(returns[c], returns[of]) if c in usable else None for c in codes]
        return {"dollar_beta": "Sensitivity to the dollar (slope)", "worst_fall": "Worst three-month fall, %",
                "fuel_trade": "Net fuel exports, % of GDP"}[kind], [x[kind] for x in self.measured()]

    def scenarios(self, mix: mixes.Mix, changes: dict[str, dict[str, float]] | None = None) -> dict:
        """Every test that fits these holdings. `changes` overrides parameters: {scenario: {param: value}}."""
        w, out, n = mix.weights, [], len(self.countries)
        specs = load_scenarios()
        fitting = [s for s in specs if not (mix.shares and s["asset"] == "bonds")]
        if mix.shares:   # the tests made for shares come first
            fitting.sort(key=lambda s: s["asset"] != "shares")
        for spec in fitting:
            params = {k: p["values"][0] for k, p in spec["params"].items()} | (changes or {}).get(spec["id"], {})
            driver, inputs = self.scenario_inputs(spec)
            r = scenarios.run(spec["kind"], params, [*inputs, *[None] * (len(w) - n)])
            total = scenarios.portfolio_impact(w, r)
            rows = []
            for k in np.flatnonzero(w[:n] > 0):
                x = inputs[k]
                rows.append({
                    "iso3": self.countries[k].iso3, "name": self.countries[k].name, "weight": clean(w[k]),
                    "driver": None if x is None else clean(x.get("beta", x.get("value"))),
                    "driver_date": None if x is None or "date" not in x else iso(x["date"]),
                    "months": None if x is None else x.get("n"),
                    "impact": clean(r.impact[k], 1), "low": clean(r.low[k], 1), "high": clean(r.high[k], 1),
                    "contribution": clean(w[k] * r.impact[k] / 100, 2)})
            rows.sort(key=lambda x: (x["contribution"] is None, x["contribution"] or 0))
            out.append({**{k: spec[k] for k in ("id", "name", "kind", "basis", "treats", "question")}, "note": spec.get("note"),
                        "driver": driver, "params": [
                            {"id": k, "label": p["label"], "unit": p["unit"], "value": params[k],
                             "default": p["values"][0], "min": p["values"][1], "max": p["values"][2]}
                            for k, p in spec["params"].items()],
                        "impact": clean(total["impact"]), "low": clean(total["low"]), "high": clean(total["high"]),
                        **portfolio.fund_impact(total["impact"], mix.fund_bn),
                        "has_range": spec["kind"] not in ("worst_fall", "replay"),
                        "estimated_share": clean(total["estimated_share"], 4), "countries": rows})
        return {"as_of": iso(self.today), "demo": self.is_demo(), "mode": mix.mode, "basis": mix.basis, "whole": mix.whole, "fund_bn": clean(mix.fund_bn),
                "total": clean(w.sum()), "skipped": [s["name"] for s in specs if s not in fitting], "text": summary.scenarios(out, mix.whole), "scenarios": out}

    def methodology(self, override=None, scheme: str | None = None) -> dict:
        s, m = self.scored(override, scheme), self.model
        base = s["score"][:, self.now]
        alt_rank = scoring.ranks(s["alt"])
        return {
            "categories": [{
                "id": c.id, "name": c.name, "covers": c.covers, "weight": c.weight,
                "active_weight": clean(s["weights"][j], 4),
                "indicators": [{k: getattr(i, k) for k in
                                ("id", "name", "short", "unit", "weight", "points", "max_age_days", "direction", "why",
                                 "connected")}
                               for i in m.indicators if i.category == c.id],
            } for j, c in enumerate(m.categories)],
            "bands": m.bands, "min_category_coverage": m.min_category_coverage,
            "min_total_coverage": m.min_total_coverage,
            "robustness": {
                "spearman": clean(scoring.spearman(base, s["alt"])),
                "countries": sorted([{"name": x.name, "iso3": x.iso3, "rank": clean(s["rank"][k], 0),
                                      "percentile_rank": clean(alt_rank[k], 0)}
                                     for k, x in enumerate(self.countries) if s["inside"][k]],
                                    key=lambda r: (r["rank"] is None, r["rank"] or 0)),
            },
            "classification": {
                **self.lists(s["scheme"]),
                "providers": [{"id": x.id, "name": x.name, "short": x.short, "document": x.document, "url": x.url,
                               "published": x.published, "checked": x.checked,
                               "emerging": sum(x.emerging(c.iso3) for c in self.countries),
                               "listed": sum(v.emerging for v in x.markets.values())} for x in classifications().values()],
                "markets": [{"iso3": c.iso3, "name": c.name, "classes": self.classes(c.iso3)} for c in self.countries],
            },
            "sources": self.sources(),
        }


def global_conditions(series: dict[str, pd.Series], errors: list[str], today: date, years: int = 5) -> dict:
    """Shape live FRED data for display. Nothing is kept: see providers/fred.py."""
    rows = []
    for code, s in series.items():
        name, unit, kind, publisher = LIVE.SERIES[code]
        c = derive.conditions(s, percent=kind == "percent")
        rise = c["largest_rise"]
        weekly = s[s.index >= pd.Timestamp(today) - pd.DateOffset(years=years)].groupby(pd.Grouper(freq="W")).tail(1)
        rows.append({"id": code, "name": name, "unit": unit, "kind": kind, "publisher": publisher,
                     "url": f"https://fred.stlouisfed.org/series/{code}", "value": clean(c["value"]), "date": iso(c["date"]),
                     "change_3m": clean(c["change_3m"]), "change_12m": clean(c["change_12m"]), "since": iso(c["since"]),
                     "largest_rise": rise and {"value": clean(rise["value"]), "date": iso(rise["date"])},
                     "history": [{"date": iso(d), "value": clean(v)} for d, v in weekly.items()]})
    return {"state": "ok" if rows else "failed", "errors": errors, "series": rows}


_loaded: tuple[tuple, Service] | None = None
_loading = threading.Lock()


def revision() -> str | None:
    """Cheap enough to poll. A new day can expire observations even if no download ran."""
    try:
        stat = store.db_path().stat()
    except FileNotFoundError:
        return None
    return f"{date.today()}-{stat.st_mtime_ns}-{stat.st_size}"


def current() -> Service | None:
    """The service for the database on disk, or None if there has been no refresh yet."""
    global _loaded
    with _loading:
        path = store.db_path()
        version = revision()
        if version is None:
            return None
        key = (str(path), version)
        if _loaded is None or _loaded[0] != key:
            obs, log = store.load(path)
            _loaded = (key, Service(obs, log, date.today(), store.load_news(path)))
        return _loaded[1]
