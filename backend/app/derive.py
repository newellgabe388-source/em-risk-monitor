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


def dollar_beta(local_per_usd: pd.Series, dollar: pd.Series, today: pd.Timestamp,
                months: int = 60, minimum: int = 36) -> dict | None:
    """Slope of a currency's monthly % change in USD value on the broad dollar's monthly % change.

    The dollar index is a monthly average, so the currency is averaged by month too.
    """
    usd_value = 1 / local_per_usd
    currency = usd_value.groupby(usd_value.index + pd.offsets.MonthEnd(0)).mean()
    both = pd.DataFrame({"y": np.log(currency).diff(), "x": np.log(dollar.sort_index()).diff()})
    both = both[both.index <= today].dropna().tail(months)
    if len(both) < minimum:
        return None
    x, y = both["x"] - both["x"].mean(), both["y"] - both["y"].mean()
    beta = float((x * y).sum() / (x ** 2).sum())
    residual = y - beta * x
    se = float(np.sqrt((residual ** 2).sum() / (len(both) - 2) / (x ** 2).sum()))
    return {"beta": beta, "se": se, "n": len(both)}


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


def indicators(obs: pd.DataFrame) -> pd.DataFrame:
    """Raw observations -> long table of indicator values, projections removed."""
    obs = obs[~obs["is_projection"].astype(bool)]
    raw_only = obs["series"].isin(["fx_usd", "cpi_yoy", "policy_rate", "gpr_share"])
    out = [obs[~raw_only].rename(columns={"series": "indicator"})]
    for _, g in obs[raw_only].groupby("country"):
        raw = {s: x.set_index("obs_date").sort_index() for s, x in g.groupby("series")}

        def add(indicator: str, values: pd.Series, like: str, label: str | None = None):
            values = values.dropna()
            if values.empty:
                return
            meta = raw[like].reindex(values.index)
            out.append(meta.assign(indicator=indicator, value=values,
                                   source_series=label or meta["source_series"])
                       .rename_axis("obs_date").reset_index().drop(columns="series"))

        if "fx_usd" in raw:
            fx = raw["fx_usd"]["value"]
            add("fx_vol", fx_volatility(fx), "fx_usd", "WS_XRU (calculated)")
            add("fx_drawdown", fx_drawdown(fx), "fx_usd", "WS_XRU (calculated)")
        if "gpr_share" in raw:
            share = raw["gpr_share"]["value"]
            add("geopolitical_risk", geopolitical_risk(share), "gpr_share",
                f"{raw['gpr_share']['source_series'].iloc[-1]} (calculated)")
        if "cpi_yoy" in raw:
            cpi = raw["cpi_yoy"]["value"]
            add("inflation", cpi, "cpi_yoy")
            add("inflation_momentum", inflation_momentum(cpi), "cpi_yoy", "WS_LONG_CPI (calculated)")
            if "policy_rate" in raw:
                add("real_policy_rate", real_policy_rate(raw["policy_rate"]["value"], cpi), "cpi_yoy",
                    "WS_CBPOL and WS_LONG_CPI (calculated)")
    return pd.concat(out, ignore_index=True)
