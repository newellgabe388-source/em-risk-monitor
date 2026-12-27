"""SYNTHETIC data for tests and interface work. Never real, always labelled DEMONSTRATION.

    DATA_DIR=/some/scratch/dir python -m tests.synthetic     (from backend/)
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

from app import store
from app.config import countries, equity, model
from app.providers.base import frame

SOURCE = "DEMONSTRATION (synthetic)"


def build(today: pd.Timestamp, seed: int = 1, markets: list | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    parts = []

    def add(country, series, dates, values, freq, projection=False):
        parts.append(pd.DataFrame({
            "country": country, "series": series, "obs_date": dates, "value": values, "unit": "", "freq": freq,
            "source": SOURCE, "source_series": "synthetic", "source_url": None, "published_at": None,
            "is_projection": projection}))

    calculated = {"inflation", "fx_vol", "fx_drawdown", "real_policy_rate", "inflation_momentum", "geopolitical_risk"}
    days = pd.bdate_range("2006-01-02", today - pd.Timedelta(days=3))
    months = pd.date_range("2005-01-31", today - pd.Timedelta(days=25), freq="ME")
    years = pd.to_datetime([f"{y}-12-31" for y in range(2005, today.year)])
    for c in markets or countries():
        level = rng.uniform(0.15, 0.75)
        for ind in model().indicators:
            if ind.id in calculated or not ind.connected:
                continue
            if c.iso3 in ("POL", "SAU") and ind.id in ("external_debt", "short_term_debt"):
                continue
            lo, hi = ind.points[0][0], ind.points[-1][0]
            rising = ind.points[-1][1] > ind.points[0][1]
            path = np.clip(level + np.cumsum(rng.normal(0, 0.04, len(years))), 0, 1)
            add(c.iso3, ind.id, years, lo + (hi - lo) * (path if rising else 1 - path), "A")
        add(c.iso3, "gdp_growth", pd.to_datetime([f"{today.year}-12-31"]), [3.0], "A", projection=True)
        add(c.iso3, "fx_usd", days, 10 * np.exp(np.cumsum(rng.normal(level * 1e-4, 0.002 + 0.01 * level, len(days)))), "D")
        if c.currency != "SAR":
            add(c.iso3, "ecb_fx_usd", days[-40:], parts[-1]["value"].to_numpy()[-40:], "D")
        for s, v in (("fuel_export_share", 10), ("fuel_import_share", 20), ("goods_exports", 3e11),
                     ("goods_imports", 2e11), ("gdp_usd", 1e12)):
            add(c.iso3, s, years, np.full(len(years), float(v)), "A")
        gpr = pd.date_range("1990-01-31", today - pd.Timedelta(days=25), freq="ME")
        add(c.iso3, "gpr_share", gpr, 0.1 * np.exp(rng.normal(0, 0.4, len(gpr))), "M")
        cpi = 4 + 8 * level * np.abs(np.sin(np.arange(len(months)) / 17 + rng.uniform(0, 6)))
        add(c.iso3, "cpi_yoy", months, cpi, "M")
        add(c.iso3, "policy_rate", months, cpi + rng.uniform(-3, 3), "M")
    add("USA", "usd_broad", months, 100 * np.exp(np.cumsum(rng.normal(0, 0.012, len(months)))), "M")

    # Share markets: swings that all share, stronger in some markets than in others, and each market's own on top.
    ends = pd.date_range("2019-08-31", today - pd.Timedelta(days=100), freq="ME")
    common = rng.normal(0.5, 4, len(ends))
    for c in markets or countries():
        add(c.iso3, "fund_return", ends, common * rng.uniform(0.5, 1.5) + rng.normal(0, 3, len(ends)), "M")
        add(c.iso3, "fund_weight", ends[-1:], [88 / len(markets or countries())], "Q")
    for ticker in equity()["benchmarks"].values():
        add(ticker, "fund_return", ends, common + rng.normal(0, 0.5, len(ends)), "M")
    add("LUX", "fund_weight", ends[-1:], [11.5], "Q")      # a market without a page of its own
    add("other", "fund_weight", ends[-1:], [0.5], "Q")     # a share without a known country
    add("USA", "tbill_3m", days, np.full(len(days), 4.0), "D")

    if any(c.iso3 == "TWN" for c in markets or countries()):
        index = 20000 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, 60)))
        quarters = pd.date_range("2020-03-31", ends[-1], freq="QE")
        price = 30 * np.exp(np.cumsum(rng.normal(0.03, 0.1, len(quarters))))
        for s, dates, values, freq in (
                ("taiex", days[-60:], index, "D"), ("taiex_return", days[-60:], index * 2, "D"),
                ("taiex_average", months[60:], 9000 * np.exp(np.cumsum(rng.normal(0.004, 0.03, len(months) - 60))), "M"),
                ("chip_share", days[-1:], [55.0], "D"), ("tsmc_share", days[-1:], [44.0], "D"), ("tsmc_close", days[-1:], [2000.0], "D"),
                ("company_weight", ends[-1:], [21.0], "Q"),
                ("company_usd", quarters, price, "Q"), ("company_local", quarters, price * 30, "Q"),
                ("exports_usd", years, np.full(len(years), 6e11), "A"), ("exports_month_usd", months[-24:], np.full(24, 5e10), "M"),
                ("tech_exports_month_usd", months[-24:], np.full(24, 3.5e10), "M"),
                ("reserves_usd", months, 4e11 * np.exp(np.cumsum(rng.normal(0.002, 0.005, len(months)))), "M")):
            add("TWN", s, dates, values, freq)
    return frame(pd.concat(parts).to_dict("records"))


if __name__ == "__main__":
    if not os.environ.get("DATA_DIR"):
        sys.exit("Set DATA_DIR to a scratch folder, so synthetic data cannot mix with real data.")
    store.save([(SOURCE, build(pd.Timestamp.today().normalize()), [])])
    print("Wrote synthetic data to", store.db_path())
