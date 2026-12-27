"""From share market levels to what the Equity markets page shows. Pure: the maths is in equity.py.

The same report serves two sets of data: monthly fund returns, which are stored, and daily indexes, which are fetched live.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import equity

ROLLING = {True: 24, False: 52}     # months, or weeks for daily data
STEP = 4                            # daily data: one point of a rolling correlation for every four weeks


def percent(x: float | None, digits: int = 1) -> float | None:
    return None if x is None or not np.isfinite(x) else round(float(x) * 100, digits)


def plain(x: float | None, digits: int = 2) -> float | None:
    return None if x is None or not np.isfinite(x) else round(float(x), digits)


def day(d) -> str | None:
    return None if d is None or pd.isna(d) else pd.Timestamp(d).date().isoformat()


def levels_from_returns(returns: pd.DataFrame) -> pd.DataFrame:
    """Monthly returns in % -> levels, 100 at the end of the month before the first one. A gap ends a market's history
    before it: returns on the far side cannot be linked to it."""
    r = returns.sort_index()
    r = r.reindex(pd.date_range(r.index[0], r.index[-1], freq="ME")) if len(r) else r
    whole = {c: r[c].loc[r[c].last_valid_index():].index[0] for c in r if r[c].notna().any()}
    out = {}
    for c, last in whole.items():
        s = r[c].loc[:last]
        holes = s[s.isna()].index
        s = s.loc[holes[-1]:].iloc[1:] if len(holes) else s
        start = pd.Series([1.0], [s.index[0] - pd.offsets.MonthEnd(1)])
        out[c] = pd.concat([start, (1 + s / 100).cumprod()]) * 100
    return pd.DataFrame(out).sort_index()


def performance(levels: pd.Series, end: pd.Timestamp, monthly: bool) -> dict[str, float | None]:
    """Return over each horizon, in %."""
    return {k: percent(v) for k, v in equity.performance(levels, end, monthly).items()}


def windows(first: pd.Timestamp, end: pd.Timestamp, monthly: bool) -> list[dict]:
    named = [("three", "3 years", 36), ("five", "5 years", 60)]
    named = named if monthly else [("year", "1 year", 12), *named]
    out = [{"id": i, "label": label, "start": equity.months_before(end, n, monthly)} for i, label, n in named]
    out = [w for w in out if w["start"] >= first - pd.Timedelta(days=5)]
    return out + ([{"id": "all", "label": f"Since {first + pd.Timedelta(days=1):%B %Y}", "start": first}] if monthly else [])


def report(levels: pd.DataFrame, benchmark: pd.Series, per_usd: pd.DataFrame, yields: pd.Series, monthly: bool, listed: list[str]) -> dict:
    """`levels` has a column for each covered market. `listed` are those on the chosen list of emerging markets."""
    per_year = equity.MONTHLY if monthly else equity.DAILY
    every = levels.assign(**{"benchmark": benchmark}).sort_index()
    first = max(every[c].first_valid_index() for c in every)        # from the first day to the last day that all of them have
    end = min(every[c].last_valid_index() for c in every)
    if not monthly:
        every = every.ffill(limit=5)                                # a market holiday: the last level still stands
    every = every.loc[first:end]
    codes = [c for c in every if c != "benchmark"]
    local = equity.in_local_currency(every[codes], per_usd)
    local_end = local.index[-1] if len(local) else None
    cash = equity.cash_returns(yields, every.index, per_year)
    coarse = every if monthly else equity.weekly(every, end)        # for beta and correlation, see equity.risk
    moves = coarse.pct_change(fill_method=None)

    out = {"end": day(end), "monthly": monthly, "currency_end": day(local_end), "horizons": list(equity.horizons(monthly)),
           "minimum": equity.MIN_TAIL, "confidence": round(equity.CONFIDENCE * 100), "windows": [], "markets": {}}
    minus = lambda a, b: {k: None if v is None or b[k] is None else percent(v - b[k]) for k, v in a.items()}
    broad = equity.performance(every["benchmark"], end, monthly)
    for c in every:
        row = {"performance": performance(every[c], end, monthly), "risk": {}}
        if c != "benchmark":
            row |= {"excess": minus(equity.performance(every[c], end, monthly), broad), "local": None, "dollar": None, "fx_effect": None}
        if local_end is not None and c in local:  # only compare periods with overlapping exchange rates
            own, dollar = (equity.performance(x[c], local_end, monthly) for x in (local, every))
            row |= {"local": {k: percent(v) for k, v in own.items()}, "dollar": {k: percent(v) for k, v in dollar.items()},
                    "fx_effect": minus(dollar, own)}
        out["markets"][c] = row

    for w in windows(first, end, monthly):
        part = every.loc[w["start"]:end]
        returns = moves.loc[moves.index > w["start"]]
        for c in every:
            r = equity.risk(part[c], part["benchmark"], cash, per_year, None if monthly else (returns[c], returns["benchmark"]))
            out["markets"][c]["risk"][w["id"]] = r and {
                "return": percent(r["return"]), "volatility": percent(r["volatility"]), "sharpe": plain(r["sharpe"]), "beta": plain(r["beta"]),
                "drawdown": percent(r["drawdown"]["value"]), "peak": day(r["drawdown"]["peak"]), "trough": day(r["drawdown"]["trough"]),
                "recovered": day(r["drawdown"]["end"]), "var": percent(r["var"]), "cvar": percent(r["cvar"]), "tail": r["tail"], "n": r["n"]}
        matrix = equity.correlations(returns[codes])
        among = [c for c in codes if c in listed]
        growth, falls = part / part.iloc[0] * 100, part.apply(equity.drawdown) * 100
        if len(part) > 300:                                         # one point a week, with the lowest point of each week for falls
            growth, falls = growth.resample("W").last(), falls.resample("W").min()
        out["windows"].append({
            "id": w["id"], "label": w["label"], "start": day(part.index[0]), "returns": len(part) - 1,
            "dates": [day(min(d, end)) for d in growth.index],
            "growth": {c: [plain(v, 1) for v in growth[c]] for c in growth},
            "drawdown": {c: [plain(v, 1) for v in falls[c]] for c in falls},
            "correlation": {"codes": codes, "matrix": [[plain(v) for v in row] for row in matrix.to_numpy()],
                            "average": plain(equity.average_correlation(matrix.loc[among, among])), "n": len(returns)}})

    size = ROLLING[monthly]
    rolled = equity.rolling_correlations(moves[codes], size)
    keep = moves.index[size:] if monthly else moves.index[size:][::-1][::STEP][::-1]
    pairs = {f"{a}-{b}": [plain(v) for v in s.reindex(keep)] for (a, b), s in rolled.items()}
    inside = [s.reindex(keep) for (a, b), s in rolled.items() if a in listed and b in listed]
    mean = pd.concat(inside, axis=1).mean(axis=1) if inside else pd.Series(np.nan, keep)
    out["rolling"] = {"size": size, "unit": "months" if monthly else "weeks", "dates": [day(d) for d in keep],
                      "average": [plain(v) for v in mean], "pairs": pairs}
    return out
