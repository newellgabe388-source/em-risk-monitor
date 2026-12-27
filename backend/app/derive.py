"""Turn raw series into model indicators. Formulas are documented in RISK_METHODOLOGY.md."""
from __future__ import annotations

import numpy as np
import pandas as pd

VOL_WINDOW = 90
DRAWDOWN_WINDOW = 252
TRADING_DAYS = 252


def fx_volatility(local_per_usd: pd.Series) -> pd.Series:
    returns = np.log(1 / local_per_usd).diff()
    return returns.rolling(VOL_WINDOW).std() * np.sqrt(TRADING_DAYS) * 100


def fx_drawdown(local_per_usd: pd.Series) -> pd.Series:
    usd_value = 1 / local_per_usd
    return (usd_value / usd_value.rolling(DRAWDOWN_WINDOW).max() - 1) * 100


def real_policy_rate(policy: pd.Series, cpi_yoy: pd.Series) -> pd.Series:
    """Only months that have both values."""
    return (policy - cpi_yoy).dropna()


def inflation_momentum(cpi_yoy: pd.Series) -> pd.Series:
    """Difference from the same month a year earlier, matched by date so gaps cannot shift it."""
    earlier = cpi_yoy.copy()
    earlier.index = earlier.index + pd.offsets.DateOffset(years=1) + pd.offsets.MonthEnd(0)
    return (cpi_yoy - earlier).dropna()


def geopolitical_risk(share: pd.Series) -> pd.Series:
    """Latest three-month average as a multiple of the average over the ten years before it."""
    return share.rolling(3).mean() / share.shift(3).rolling(120).mean()


def reserve_cover(reserves: pd.Series, imports: pd.Series) -> pd.Series:
    """Reserves at the end of a year, in months of that year's imports of goods, services and primary income."""
    return (reserves / (imports / 12)).dropna()


def debt_to_income(debt: pd.Series, gdp: pd.Series, primary_income: pd.Series) -> pd.Series:
    """External debt, % of gross national income, which is GDP plus net primary income from abroad."""
    return (debt / (gdp + primary_income) * 100).dropna()


def debt_to_reserves(short_term_debt: pd.Series, reserves: pd.Series) -> pd.Series:
    """External debt with an original maturity of up to a year, % of reserves on the same day."""
    return (short_term_debt / reserves * 100).dropna()


def fit(y: pd.Series, x: pd.Series) -> dict:
    """Straight line through (x, y) by least squares: the slope, its standard error and the number of points."""
    x, y = x - x.mean(), y - y.mean()
    beta = float((x * y).sum() / (x ** 2).sum())
    residual = y - beta * x
    return {"beta": beta, "se": float(np.sqrt((residual ** 2).sum() / (len(x) - 2) / (x ** 2).sum())), "n": len(x)}


def dollar_beta(local_per_usd: pd.Series, dollar: pd.Series, today: pd.Timestamp,
                months: int = 60, minimum: int = 36) -> dict | None:
    """Slope of a currency's monthly % change in USD value on the broad dollar's monthly % change.

    The dollar index is a monthly average, so the currency is averaged by month too.
    """
    usd_value = 1 / local_per_usd
    currency = usd_value.groupby(usd_value.index + pd.offsets.MonthEnd(0)).mean()
    both = pd.DataFrame({"y": np.log(currency).diff(), "x": np.log(dollar.sort_index()).diff()})
    both = both[both.index <= today].dropna().tail(months)
    return fit(both["y"], both["x"]) if len(both) >= minimum else None


def worst_fall(local_per_usd: pd.Series, since: str = "2008-01-01", days: int = 63) -> dict | None:
    """Largest fall in USD value over any window of `days` trading days, in % (0 if it never fell)."""
    change = ((1 / local_per_usd).pct_change(days) * 100).loc[since:].dropna()
    if change.empty:
        return None
    return {"value": min(float(change.min()), 0.0), "date": change.idxmin()}


def net_fuel_exports(raw: dict[str, pd.Series], today: pd.Timestamp, max_age_days: int = 1200) -> dict | None:
    """Fuel exports minus fuel imports, % of GDP, in the latest year that has every input."""
    names = ["fuel_export_share", "fuel_import_share", "goods_exports", "goods_imports", "gdp_usd"]
    if any(n not in raw for n in names):
        return None
    t = pd.DataFrame({n: raw[n] for n in names}).dropna()
    t = t[t.index <= today]
    if t.empty or (today - t.index[-1]).days > max_age_days:
        return None
    last = t.iloc[-1]
    net = last["fuel_export_share"] * last["goods_exports"] - last["fuel_import_share"] * last["goods_imports"]
    return {"value": float(net / last["gdp_usd"]), "date": t.index[-1]}


def changes_over(s: pd.Series, days: int, percent: bool = False) -> pd.Series:
    """Each value against the last one known `days` calendar days earlier: in % or in points."""
    s = s.sort_index()
    dates = s.index[s.index - pd.Timedelta(days=days) >= s.index[0]]
    now, before = s.loc[dates], s.asof(dates - pd.Timedelta(days=days)).to_numpy()
    return (now / before - 1) * 100 if percent else now - before


def conditions(s: pd.Series, percent: bool) -> dict:
    """Latest value, its changes, and the largest 12-month rise on record, which puts a scenario shock in scale."""
    out = {"value": float(s.iloc[-1]), "date": s.index[-1], "since": s.index[0]}
    for name, days in (("change_3m", 91), ("change_12m", 365)):
        c = changes_over(s, days, percent)
        out[name] = float(c.iloc[-1]) if len(c) else None
    year = changes_over(s, 365, percent)
    out["largest_rise"] = {"value": float(year.max()), "date": year.idxmax()} if len(year) and year.max() > 0 else None
    return out


# Series that are turned into indicators here. The amounts in dollars come from national sources, for a market the World Bank
# leaves out: its ratios are built from them on the World Bank's definitions.
RAW = ("fx_usd", "cpi_yoy", "policy_rate", "gpr_share", "gdp_usd", "reserves_usd", "imports_income_usd", "primary_income_usd",
       "external_debt_usd", "short_term_debt_usd")


def indicators(obs: pd.DataFrame, wanted: set[str]) -> pd.DataFrame:
    """Raw observations -> long table of indicator values, projections removed. `wanted` are the model's indicators."""
    obs = obs[~obs["is_projection"].astype(bool)]
    out = [obs[obs["series"].isin(wanted)].rename(columns={"series": "indicator"})]
    for _, g in obs[obs["series"].isin(RAW)].groupby("country"):
        raw = {s: x.set_index("obs_date").sort_index() for s, x in g.groupby("series")}

        def add(indicator: str, calculate, *inputs: str, dated: int = 0, label: bool = True):
            """Names every input's source. The dates and the link are those of input number `dated`."""
            if any(k not in raw for k in inputs):
                return
            values = calculate(*(raw[k]["value"] for k in inputs)).dropna()
            if values.empty:
                return
            latest = [raw[k].iloc[-1] for k in inputs]
            meta = raw[inputs[dated]].reindex(values.index)
            names = {"source": " and ".join(dict.fromkeys(x["source"] for x in latest)),
                     "source_series": " and ".join(dict.fromkeys(x["source_series"] for x in latest)) + " (calculated)"} if label else {}
            out.append(meta.assign(indicator=indicator, value=values, **names)
                       .rename_axis("obs_date").reset_index().drop(columns="series"))

        add("fx_vol", fx_volatility, "fx_usd")
        add("fx_drawdown", fx_drawdown, "fx_usd")
        add("geopolitical_risk", geopolitical_risk, "gpr_share")
        add("inflation", lambda cpi: cpi, "cpi_yoy", label=False)
        add("inflation_momentum", inflation_momentum, "cpi_yoy")
        add("real_policy_rate", real_policy_rate, "policy_rate", "cpi_yoy", dated=1)
        add("reserves_months", reserve_cover, "reserves_usd", "imports_income_usd", dated=1)
        add("external_debt", debt_to_income, "external_debt_usd", "gdp_usd", "primary_income_usd")
        add("short_term_debt", debt_to_reserves, "short_term_debt_usd", "reserves_usd")
    return pd.concat(out, ignore_index=True)
