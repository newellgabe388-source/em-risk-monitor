"""Join stored data, configuration and scoring into the answers the API returns."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from . import derive, facts, portfolio, scenarios, scoring, store
from .config import Country, Model, countries as all_countries, model as load_model, scenarios as load_scenarios
from .providers import LIVE, NEWS

DEMO_PREFIX = "DEMO"


def clean(x, digits: int = 2):
    """JSON-safe number: NaN becomes None."""
    if x is None or (isinstance(x, float) and math.isnan(x)) or pd.isna(x):
        return None
    return round(float(x), digits)


def iso(d) -> str | None:
    return None if d is None or pd.isna(d) else pd.Timestamp(d).date().isoformat()


@dataclass
class AsOf:
    """What was known for each country, date and indicator. Arrays are [country, date, indicator]."""
    dates: pd.DatetimeIndex
    values: np.ndarray      # NaN if missing or stale
    norm: np.ndarray
    row: np.ndarray         # index of the source row in the indicator table, -1 if none
    stale: np.ndarray


def score_dates(model: Model, today: pd.Timestamp) -> pd.DatetimeIndex:
    """Month-ends, plus today and the same day last year."""
    months = pd.date_range(model.history_start, today, freq="ME")
    return months.union([today, today - pd.DateOffset(years=1)])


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
        self.ind = derive.indicators(self.obs)
        self.panel = as_of(self.ind, self.model, self.countries, score_dates(self.model, self.today))
        self.now = self.panel.dates.get_loc(self.today)
        self.year_ago = self.panel.dates.get_loc(self.today - pd.DateOffset(years=1))
        self._cache: dict[tuple, dict] = {}
        self._measured: list[dict] | None = None

    # ---- scoring ---------------------------------------------------------------------------

    def weights(self, override: dict[str, float] | None) -> np.ndarray:
        if not override:
            return self.model.category_weights
        w = np.array([override.get(c.id, 0.0) for c in self.model.categories], float)
        return w / w.sum()

    def scored(self, override: dict[str, float] | None) -> dict:
        """Score every country on every date, once per weight set."""
        w = self.weights(override)
        key = tuple(np.round(w, 6))
        if key in self._cache:
            return self._cache[key]
        m, norm = self.model, self.panel.norm
        C, T, I = norm.shape
        args = (m.category_index, m.indicator_weights, w, m.min_category_coverage, m.min_total_coverage)
        r = scoring.score(norm.reshape(C * T, I), *args)
        latest = norm[:, self.now, :]
        alt = scoring.score(scoring.percentile_normalise(latest), *args).score
        out = {
            "weights": w,
            "score": r.score.reshape(C, T), "categories": r.categories.reshape(C, T, -1),
            "contrib": r.contributions.reshape(C, T, I), "effective": r.effective_weights.reshape(C, T, I),
            "coverage": r.coverage.reshape(C, T), "low": r.low.reshape(C, T), "high": r.high.reshape(C, T),
            "sens": scoring.weight_sensitivity(latest, *args),
            "alt": alt,
        }
        out["rank"] = scoring.ranks(out["score"][:, self.now])
        if len(self._cache) >= 32:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = out
        return out

    # ---- pieces ----------------------------------------------------------------------------

    def summary(self, c: int, s: dict) -> dict:
        t, t0 = self.now, self.year_ago
        country, score = self.countries[c], clean(s["score"][c, t], 1)
        before = clean(s["score"][c, t0], 1)
        cover = s["coverage"][c]
        return {
            "iso3": country.iso3, "iso_n3": country.iso_n3, "name": country.name, "region": country.region,
            "score": score, "band": self.model.band(score), "rank": clean(s["rank"][c], 0),
            "score_year_ago": before,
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

    def movers(self, s: dict, c: int | None = None, limit: int = 8) -> list[dict]:
        """Indicators whose contribution to the score changed most over 12 months.

        Across all countries (c is None), skip any country whose set of usable indicators
        changed: its contributions moved partly because data arrived or expired."""
        t, t0 = self.now, self.year_ago
        rows = []
        for k in (range(len(self.countries)) if c is None else [c]):
            if np.isnan(s["score"][k, t]) or np.isnan(s["score"][k, t0]):
                continue
            if c is None and self.coverage_changed(k, s):
                continue
            delta = s["contrib"][k, t] - s["contrib"][k, t0]
            for i, d in enumerate(delta):
                if abs(d) < 0.05:
                    continue
                ind = self.model.indicators[i]
                rows.append({
                    "iso3": self.countries[k].iso3, "country": self.countries[k].name,
                    "indicator": ind.id, "name": ind.name, "unit": ind.unit, "delta": clean(d, 2),
                    "value": clean(self.panel.values[k, t, i]), "value_year_ago": clean(self.panel.values[k, t0, i]),
                    "obs_date": self.obs_date(k, t, i), "obs_date_year_ago": self.obs_date(k, t0, i),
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
                "source": source, "affects_scores": not is_news, "status": g.iloc[0]["status"], "errors": g.iloc[0]["errors"] or None,
                "last_attempt": g.iloc[0]["run_at"].isoformat() + "Z",
                "last_success": good.iloc[0]["run_at"].isoformat() + "Z" if len(good) else None,
                "observations": count, "latest_observation": iso(newest),
            })
        return out

    def last_refresh(self) -> dict:
        """When scored data was last downloaded. Scores carry today's date even if the data is old."""
        good = self.log[(self.log["status"] != "failed") & (self.log["source"] != NEWS.NAME)]
        if good.empty:
            return {"date": None, "days": None}
        when = pd.Timestamp(good["run_at"].max())
        return {"date": iso(when), "days": max((self.today - when.normalize()).days, 0)}

    def headlines(self, iso3: str | None = None, limit: int = 8, per_country: int | None = None) -> list[dict]:
        """Newest first. `per_country` stops one country from filling a mixed list."""
        if self.news is None or self.news.empty:
            return []
        n = self.news if iso3 is None else self.news[self.news["country"] == iso3]
        if per_country:
            n = n.groupby("country", sort=False).head(per_country)
        names = {c.iso3: c.name for c in self.countries}
        return [{"iso3": r.country, "country": names[r.country], "title": r.title, "url": r.url, "domain": r.domain,
                 "seen_at": iso(r.seen_at)} for r in n[n["country"].isin(names)].head(limit).itertuples()]

    def is_demo(self) -> bool:
        return bool(self.obs["source"].str.startswith(DEMO_PREFIX).any())

    # ---- API answers -----------------------------------------------------------------------

    def overview(self, override=None) -> dict:
        s = self.scored(override)
        rows = [self.summary(c, s) for c in range(len(self.countries))]
        rows.sort(key=lambda r: (r["rank"] is None, r["rank"] or 0, r["name"]))
        return {"as_of": iso(self.today), "demo": self.is_demo(), "custom_weights": bool(override),
                "countries": rows, "movers": self.movers(s), "sources": self.sources(),
                "news": self.headlines(per_country=2), "refresh": self.last_refresh()}

    def country(self, iso3: str, override=None) -> dict:
        c = next(k for k, x in enumerate(self.countries) if x.iso3 == iso3)
        s, t, t0, m = self.scored(override), self.now, self.year_ago, self.model
        categories = []
        for j, cat in enumerate(m.categories):
            items = []
            for i, ind in enumerate(m.indicators):
                if ind.category != cat.id:
                    continue
                r = self.panel.row[c, t, i]
                rec = self.ind.loc[r] if r >= 0 else None
                items.append({
                    "id": ind.id, "name": ind.name, "unit": ind.unit, "why": ind.why, "direction": ind.direction,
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
            categories.append({"id": cat.id, "name": cat.name, "weight": clean(s["weights"][j], 4),
                               "score": clean(s["categories"][c, t, j], 1),
                               "score_year_ago": clean(s["categories"][c, t0, j], 1), "indicators": items})
        return {"as_of": iso(self.today), "year_ago": iso(self.panel.dates[t0]), "demo": self.is_demo(),
                "summary": self.summary(c, s), "fx_note": self.countries[c].fx_note,
                "currency": self.countries[c].currency, "categories": categories,
                "movers": self.movers(s, c, limit=20), "history": self.history(c, s),
                "fx": self.fx_index(iso3), "news": self.headlines(iso3)}

    def facts(self, iso3: str, override=None) -> dict:
        """Numbered, sourced statements about one country, for the report and the AI assistant."""
        c = next(k for k, x in enumerate(self.countries) if x.iso3 == iso3)
        detail = self.country(iso3, override)
        return {"as_of": detail["as_of"], "demo": detail["demo"], "name": self.countries[c].name,
                "facts": facts.build(detail, self.measured()[c], detail["news"])}

    def history(self, c: int, s: dict) -> list[dict]:
        out = []
        for t, d in enumerate(self.panel.dates):
            if t == self.year_ago and not d.is_month_end:
                continue   # only there for the 12-month comparison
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

    def compare(self, codes: list[str], override=None) -> dict:
        s = self.scored(override)
        idx = {x.iso3: k for k, x in enumerate(self.countries)}
        table = [{
            "id": ind.id, "name": ind.name, "unit": ind.unit, "category": ind.category,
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
            self._measured = []
            for c in self.countries:
                own = {s: v for (iso3, s), v in raw.items() if iso3 == c.iso3}
                fx = own.get("fx_usd")
                self._measured.append({
                    "dollar_beta": None if fx is None or dollar is None else derive.dollar_beta(fx, dollar, self.today),
                    "worst_fall": None if fx is None else derive.worst_fall(fx),
                    "fuel_trade": derive.net_fuel_exports(own, self.today),
                })
        return self._measured

    def _holdings(self, holdings: dict[str, float]) -> np.ndarray:
        return np.array([holdings.get(c.iso3, 0.0) for c in self.countries], float)

    def portfolio(self, holdings: dict[str, float], override=None) -> dict:
        s, t, w = self.scored(override), self.now, self._holdings(holdings)
        score = s["score"][:, t]
        p = portfolio.analyse(w, score)
        held = [k for k in range(len(w)) if w[k] > 0]
        rows = [{"iso3": self.countries[k].iso3, "name": self.countries[k].name, "region": self.countries[k].region,
                 "weight": clean(w[k]), "share": clean(p.share[k], 4), "score": clean(score[k], 1),
                 "band": self.model.band(clean(score[k], 1)), "contribution": clean(p.contribution[k], 2),
                 "risk_share": clean(p.risk_share[k], 4), "coverage": clean(s["coverage"][k, t], 3)} for k in held]
        regions: dict[str, float] = {}
        for k in held:
            regions[self.countries[k].region] = regions.get(self.countries[k].region, 0) + w[k]
        categories = []
        for j, cat in enumerate(self.model.categories):
            q = portfolio.analyse(w, s["categories"][:, t, j])
            categories.append({"id": cat.id, "name": cat.name, "score": clean(q.score, 1),
                               "scored_share": clean(q.scored_share, 4)})
        ok = ~np.isnan(score)
        return {
            "as_of": iso(self.today), "demo": self.is_demo(), "total": clean(w.sum()), "rest": clean(100 - w.sum()),
            "score": clean(p.score, 1), "scored_share": clean(p.scored_share, 4),
            "bounds": [clean(portfolio.analyse(w, np.where(ok, s[b][:, t], np.nan)).score, 1) for b in ("low", "high")],
            "equal_weight_score": clean(score[ok].mean(), 1) if ok.any() else None,
            "hhi": clean(p.hhi, 3), "effective_countries": clean(p.effective, 1), "held": len(held),
            "top3_share": clean(p.top3, 4),
            "countries": sorted(rows, key=lambda r: -r["weight"]),
            "regions": [{"region": r, "weight": clean(v), "share": clean(v / w.sum(), 4)}
                        for r, v in sorted(regions.items(), key=lambda x: -x[1])],
            "categories": categories,
        }

    def scenarios(self, holdings: dict[str, float], changes: dict[str, dict[str, float]] | None = None) -> dict:
        """All scenarios for these holdings. `changes` overrides parameters: {scenario: {param: value}}."""
        w, m = self._holdings(holdings), self.model
        # Category scores do not depend on the user's category weights.
        categories = self.scored(None)["categories"][:, self.now, :]
        out = []
        for spec in load_scenarios():
            params = {k: p["values"][0] for k, p in spec["params"].items()} | (changes or {}).get(spec["id"], {})
            kind = spec["kind"]
            if kind == "tilted":
                j = next(j for j, c in enumerate(m.categories) if c.id == spec["category"])
                inputs = [None if np.isnan(v) else {"value": float(v)} for v in categories[:, j]]
                driver = f"{m.categories[j].name} score"
            else:
                inputs = [x[kind] for x in self.measured()]
                driver = {"dollar_beta": "Sensitivity to the dollar (slope)", "worst_fall": "Worst three-month fall, %",
                          "fuel_trade": "Net fuel exports, % of GDP"}[kind]
            r = scenarios.run(kind, params, inputs)
            total = scenarios.portfolio_impact(w, r)
            rows = []
            for k in np.flatnonzero(w > 0):
                x = inputs[k]
                rows.append({
                    "iso3": self.countries[k].iso3, "name": self.countries[k].name, "weight": clean(w[k]),
                    "driver": None if x is None else clean(x.get("beta", x.get("value"))),
                    "driver_date": None if x is None or "date" not in x else iso(x["date"]),
                    "months": None if x is None else x.get("n"),
                    "impact": clean(r.impact[k], 1), "low": clean(r.low[k], 1), "high": clean(r.high[k], 1),
                    "contribution": clean(w[k] * r.impact[k] / 100, 2)})
            rows.sort(key=lambda x: (x["contribution"] is None, x["contribution"] or 0))
            out.append({**{k: spec[k] for k in ("id", "name", "kind", "basis", "treats", "question")},
                        "driver": driver, "params": [
                            {"id": k, "label": p["label"], "unit": p["unit"], "value": params[k],
                             "default": p["values"][0], "min": p["values"][1], "max": p["values"][2]}
                            for k, p in spec["params"].items()],
                        "impact": clean(total["impact"]), "low": clean(total["low"]), "high": clean(total["high"]),
                        "has_range": kind != "worst_fall",
                        "estimated_share": clean(total["estimated_share"], 4), "countries": rows})
        return {"as_of": iso(self.today), "demo": self.is_demo(), "total": clean(w.sum()), "scenarios": out}

    def methodology(self, override=None) -> dict:
        s, m = self.scored(override), self.model
        base = s["score"][:, self.now]
        alt_rank = scoring.ranks(s["alt"])
        return {
            "categories": [{
                "id": c.id, "name": c.name, "weight": c.weight, "active_weight": clean(s["weights"][j], 4),
                "indicators": [{k: getattr(i, k) for k in
                                ("id", "name", "unit", "weight", "points", "max_age_days", "direction", "why", "connected")}
                               for i in m.indicators if i.category == c.id],
            } for j, c in enumerate(m.categories)],
            "bands": m.bands, "min_category_coverage": m.min_category_coverage,
            "min_total_coverage": m.min_total_coverage,
            "robustness": {
                "spearman": clean(scoring.spearman(base, s["alt"])),
                "countries": sorted([{"name": x.name, "iso3": x.iso3, "rank": clean(s["rank"][k], 0),
                                      "percentile_rank": clean(alt_rank[k], 0)}
                                     for k, x in enumerate(self.countries)],
                                    key=lambda r: (r["rank"] is None, r["rank"] or 0)),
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


def current() -> Service | None:
    """The service for the database on disk, or None if there has been no refresh yet."""
    global _loaded
    path = store.db_path()
    if not path.exists():
        return None
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size, date.today())
    if _loaded is None or _loaded[0] != key:
        obs, log = store.load(path)
        _loaded = (key, Service(obs, log, date.today(), store.load_news(path)))
    return _loaded[1]
