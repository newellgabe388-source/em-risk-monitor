"""Share market risk measures. Formulas are explained in RISK_METHODOLOGY.md. Pure, and never part of the country score.

The input is always a table of levels: one column per market, one row per date, in US dollars with dividends reinvested.
Returns are fractions here (0.05 is 5%). service.py turns them into percentages.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MONTHLY, DAILY = 12, 252            # returns per year
CONFIDENCE = 0.95
MIN_TAIL = 60                       # value at risk needs at least this many returns: 5% of 60 is only three
MAX_FX_AGE = pd.Timedelta(days=5)   # an exchange rate older than this does not belong to the date


# ---- one market --------------------------------------------------------------------------------

def annualised(growth: float, years: float) -> float:
    """Growth factor over the whole period -> average compound return per year."""
    return growth ** (1 / years) - 1


def volatility(returns: pd.Series, per_year: float) -> float:
    """Sample standard deviation of the returns, scaled to a year with the square root of time."""
    return float(returns.std(ddof=1) * np.sqrt(per_year))


def sharpe(returns: pd.Series, cash: pd.Series, per_year: float) -> float:
    """Average return above cash for each unit of its volatility, both per year."""
    excess = (returns - cash).dropna()
    return float(excess.mean() / excess.std(ddof=1) * np.sqrt(per_year))


def beta(returns: pd.Series, benchmark: pd.Series) -> float:
    """Average % move of the market when the benchmark moves by 1%: covariance divided by the benchmark's variance."""
    own, other = returns.dropna().align(benchmark.dropna(), join="inner")
    return float(own.cov(other) / other.var())


def value_at_risk(returns: pd.Series, confidence: float = CONFIDENCE) -> float:
    """Historical: the loss that was exceeded in only 5% of the periods. A positive number is a loss."""
    return float(-returns.quantile(1 - confidence))


def expected_shortfall(returns: pd.Series, confidence: float = CONFIDENCE) -> tuple[float, int]:
    """Conditional value at risk: the average loss in those worst periods, and how many there were."""
    tail = returns[returns <= returns.quantile(1 - confidence)]
    return float(-tail.mean()), len(tail)


def drawdown(levels: pd.Series) -> pd.Series:
    """Fall from the highest level so far, zero or negative."""
    return levels / levels.cummax() - 1


def worst_drawdown(levels: pd.Series) -> dict:
    """The deepest fall from a peak, with its dates. `end` is when the old peak was reached again, or None."""
    path = drawdown(levels)
    trough = path.idxmin()
    peak = levels[:trough].idxmax()
    after = levels[trough:]
    back = after[after >= levels[peak]]
    return {"value": float(path.min()), "peak": peak, "trough": trough, "end": back.index[0] if path.min() < 0 and len(back) else None}


# ---- dates -------------------------------------------------------------------------------------

def months_before(end: pd.Timestamp, months: int, monthly: bool) -> pd.Timestamp:
    day = end - pd.DateOffset(months=months)
    return day + pd.offsets.MonthEnd(0) if monthly else day


def level_at(levels: pd.Series, day: pd.Timestamp) -> float:
    """The last level on or before a day, if there is one within a week of it."""
    known = levels[:day].dropna()
    return float(known.iloc[-1]) if len(known) and day - known.index[-1] <= pd.Timedelta(days=7) else np.nan


def horizons(monthly: bool) -> dict[str, int | None]:
    """Name -> months back. None stands for a day or the turn of the year."""
    return ({} if monthly else {"day": None}) | {"month": 1, "ytd": None, "year": 12, "three": 36, "five": 60}


def performance(levels: pd.Series, end: pd.Timestamp, monthly: bool) -> dict[str, float | None]:
    """Return over each horizon up to `end`. Horizons beyond one year are given per year."""
    out, last = {}, level_at(levels, end)
    for name, months in horizons(monthly).items():
        if name == "day":
            known = levels[:end].dropna()
            start = float(known.iloc[-2]) if len(known) > 1 else np.nan
        else:
            start = level_at(levels, pd.Timestamp(end.year - 1, 12, 31) if months is None else months_before(end, months, monthly))
        growth = last / start
        value = annualised(growth, months / 12) if months and months > 12 else growth - 1
        out[name] = float(value) if np.isfinite(value) else None
    return out


def weekly(levels: pd.DataFrame, end: pd.Timestamp) -> pd.DataFrame:
    """Levels on `end` and on the same weekday in every week before it, so that no week is cut short."""
    count = (end - levels.index[0]).days // 7
    return levels.reindex(pd.date_range(end=end, periods=count + 1, freq="7D"), method="ffill", tolerance=pd.Timedelta(days=5))


def in_local_currency(levels: pd.DataFrame, per_usd: pd.DataFrame) -> pd.DataFrame:
    """The same investment counted in local money: US dollar level times local currency per dollar.

    It ends on the last day for which every currency has a rate, so all markets cover the same days."""
    known = {c: per_usd[c].dropna() for c in levels if c in per_usd and per_usd[c].notna().any()}
    if not known:
        return pd.DataFrame(index=levels.index[:0])
    rates = {c: r.reindex(levels.index, method="ffill", tolerance=MAX_FX_AGE) for c, r in known.items()}
    return pd.DataFrame({c: levels[c] * r for c, r in rates.items()})[:min(r.index[-1] for r in known.values())]


# ---- many markets ------------------------------------------------------------------------------

def cash_returns(yields: pd.Series, dates: pd.DatetimeIndex, per_year: float) -> pd.Series:
    """What a three-month US Treasury bill earned over each period: the yield (% a year) at the period's start."""
    at_start = yields.sort_index().reindex(dates, method="ffill", tolerance=pd.Timedelta(days=10)).shift(1)
    return at_start / 100 / per_year


def correlations(returns: pd.DataFrame, minimum: int = 24) -> pd.DataFrame:
    """Correlation of every pair, from the dates both have. Too few of them gives no number."""
    return returns.corr(min_periods=minimum)


def average_correlation(matrix: pd.DataFrame) -> float | None:
    """Mean over all pairs of different markets."""
    pairs = matrix.to_numpy()[np.triu_indices(len(matrix), 1)]
    pairs = pairs[np.isfinite(pairs)]
    return float(pairs.mean()) if len(pairs) else None


def rolling_correlations(returns: pd.DataFrame, window: int) -> dict[tuple[str, str], pd.Series]:
    """For every pair, the correlation over the last `window` returns, at each date."""
    names = list(returns)
    return {(a, b): returns[a].rolling(window).corr(returns[b]) for i, a in enumerate(names) for b in names[i + 1:]}


def risk(levels: pd.Series, benchmark: pd.Series, cash: pd.Series, per_year: float,
         together: tuple[pd.Series, pd.Series] | None = None) -> dict | None:
    """Every measure for one market over one window. None if the market has a gap in it.

    `together` holds returns of the market and the benchmark measured less often. Markets close at different hours, so for
    one day's returns the beta would come out too low."""
    if levels.isna().any() or len(levels) < 13:
        return None
    returns = levels.pct_change().dropna()
    years = (levels.index[-1] - levels.index[0]).days / 365.25 if per_year == DAILY else len(returns) / per_year
    own, other = together or (returns, benchmark.pct_change())
    enough = len(returns) >= MIN_TAIL
    shortfall, tail = expected_shortfall(returns) if enough else (None, 0)
    return {"return": annualised(levels.iloc[-1] / levels.iloc[0], years), "volatility": volatility(returns, per_year),
            "drawdown": worst_drawdown(levels), "sharpe": sharpe(returns, cash, per_year), "beta": beta(own, other),
            "var": value_at_risk(returns) if enough else None, "cvar": shortfall, "tail": tail, "n": len(returns)}


# ---- a portfolio of markets --------------------------------------------------------------------

def tracking(weights: pd.Series, other: pd.Series, returns: pd.DataFrame, per_year: float) -> float | None:
    """Tracking error that comes from the country weights alone: the volatility of the difference in return between two mixes of the
    same markets. Each mix is scaled to 100% of the markets with a complete history."""
    usable = [c for c in returns if returns[c].notna().all()]
    a, b = (w.reindex(usable).fillna(0) for w in (weights, other))
    if not a.sum() or not b.sum():
        return None
    return volatility(returns[usable] @ (a / a.sum() - b / b.sum()), per_year)


def portfolio_risk(weights: pd.Series, returns: pd.DataFrame, per_year: float, minimum: int = 36) -> dict | None:
    """Volatility of a mix that is held at fixed weights, and each market's part in it.

    volatility = sqrt(w' C w), with C the covariance matrix of the returns. The part of market i is w[i] * (C w)[i] / (w' C w),
    and the parts add up to 1. Only markets with a complete history count: `covered` is their share of the weight.
    """
    held = weights[weights > 0]
    usable = [c for c in held.index if c in returns and returns[c].notna().all()]
    if not usable or len(returns) < minimum:
        return None
    w = held[usable] / held[usable].sum()
    c = returns[usable].cov().to_numpy() * per_year
    own = np.sqrt(np.diag(c))
    marginal = c @ w.to_numpy()
    variance = float(w.to_numpy() @ marginal)
    mix = returns[usable] @ w
    return {"volatility": float(np.sqrt(variance)), "covered": float(held[usable].sum() / held.sum()), "n": len(returns),
            # What the volatility would be if all markets moved in step. The difference is what spreading the money achieved.
            "undiversified": float(w.to_numpy() @ own),
            "parts": {k: float(v) for k, v in zip(usable, w.to_numpy() * marginal / variance)},
            "volatilities": {k: float(v) for k, v in zip(usable, own)}, "returns": mix}
