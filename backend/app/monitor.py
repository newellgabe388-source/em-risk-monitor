"""Short-horizon research signals. These never enter the country score."""
from __future__ import annotations

import numpy as np
import pandas as pd

FX_WINDOWS = (1, 5, 20)
MAX_FX_AGE = 5  # calendar days
SCORE_RISE = 3  # points in 30 days
FX_FALL = 2     # percentage loss over five fixings


def largest_move(moves: dict[str, float | None]) -> str | None:
    """Largest one-day move in either direction, breaking ties in displayed returns by ISO code."""
    sizes = {code: abs(v) for code, v in moves.items() if v is not None and np.isfinite(v) and v != 0}
    return min(sizes, key=lambda code: (-sizes[code], code), default=None)


def daily_rates(rows: pd.DataFrame, codes: list[str]) -> pd.DataFrame:
    """One row per fixing date of the source that covers most currencies, the ECB.

    A currency from another source keeps to those dates, so all changes cover the same days. Its own market can be closed on one of
    them. It then counts at its last closing rate, if that is at most MAX_FX_AGE days old."""
    table = rows.pivot(index="obs_date", columns="country", values="value").reindex(columns=codes)
    table = table.sort_index().where(lambda x: np.isfinite(x) & (x > 0))
    if rows.empty:
        return table
    main = rows.groupby("source")["country"].nunique().idxmax()
    dates = pd.DatetimeIndex(sorted(rows.loc[rows["source"] == main, "obs_date"].unique()))
    out = table.reindex(dates)
    for c in rows.loc[rows["source"] != main, "country"].unique():
        out[c] = table[c].dropna().reindex(dates, method="ffill", tolerance=pd.Timedelta(days=MAX_FX_AGE))
    return out


def currencies(obs: pd.DataFrame, codes: list[str], today: pd.Timestamp) -> dict:
    """Use the same two dates for everyone, even if one currency missed a fixing."""
    rows = obs[(obs["series"] == "ecb_fx_usd") & ~obs["is_projection"].astype(bool)
               & (obs["obs_date"] <= today) & obs["country"].isin(codes)]
    table = daily_rates(rows, codes)
    end = table.index[-1] if len(table) else None
    stale = end is not None and (today - end).days > MAX_FX_AGE
    dates, returns = {}, {}
    for n in FX_WINDOWS:
        dates[n] = table.index[-1 - n] if len(table) > n else None
        # Rates are local units per dollar. A rise in the quote means a loss to a USD investor.
        returns[n] = ((table.iloc[-1 - n] / table.iloc[-1] - 1) * 100).to_numpy(float) \
            if dates[n] is not None and not stale else np.full(len(codes), np.nan)
    sources = [{"name": name, "url": g["source_url"].iloc[-1], "countries": [c for c in codes if c in set(g["country"])]}
               for name, g in rows.groupby("source")]
    return {"end": end, "stale": stale, "starts": dates, "returns": returns,
            "sources": sorted(sources, key=lambda s: -len(s["countries"]))}


def signals(band: str | None, change: float | None, fx: float | None) -> list[str]:
    reasons = []
    if band in ("Elevated", "High"):
        reasons.append("level")
    if change is not None and change >= SCORE_RISE:
        reasons.append("rise")
    if fx is not None and fx <= -FX_FALL:
        reasons.append("fx")
    return reasons


def score_moves(scores: np.ndarray, effective: np.ndarray, now: int, before: int) -> np.ndarray:
    """Omit moves where a different mix of inputs might masquerade as a change in risk."""
    comparable = ((effective[:, now] > 0) == (effective[:, before] > 0)).all(axis=1)
    return np.where(comparable, scores[:, now] - scores[:, before], np.nan)


def average_history(scores: np.ndarray) -> np.ndarray:
    """Follow today's scored markets. A missing member leaves a gap in the average."""
    cohort = scores[np.isfinite(scores[:, -1])]
    return cohort.mean(axis=0) if len(cohort) else np.full(scores.shape[1], np.nan)
