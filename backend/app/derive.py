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


def indicators(obs: pd.DataFrame) -> pd.DataFrame:
    """Raw observations -> long table of indicator values, projections removed."""
    obs = obs[~obs["is_projection"].astype(bool)]
    out = [obs[~obs["series"].isin(["fx_usd", "cpi_yoy", "policy_rate"])].rename(columns={"series": "indicator"})]
    for _, g in obs[obs["series"].isin(["fx_usd", "cpi_yoy", "policy_rate"])].groupby("country"):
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
        if "cpi_yoy" in raw:
            cpi = raw["cpi_yoy"]["value"]
            add("inflation", cpi, "cpi_yoy")
            add("inflation_momentum", inflation_momentum(cpi), "cpi_yoy", "WS_LONG_CPI (calculated)")
            if "policy_rate" in raw:
                add("real_policy_rate", real_policy_rate(raw["policy_rate"]["value"], cpi), "cpi_yoy",
                    "WS_CBPOL and WS_LONG_CPI (calculated)")
    return pd.concat(out, ignore_index=True)
