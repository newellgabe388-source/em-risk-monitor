"""Portfolio maths. Pure functions over arrays, one entry per country, NaN = not scored."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def fund_impact(percent: float, fund_bn: float | None) -> dict:
    """Convert a percentage of the entire fund before rounding any of the inputs."""
    if not np.isfinite(percent):
        return {"bps": None, "usd_m": None}
    return {"bps": round(float(percent) * 100, 2),
            "usd_m": None if fund_bn is None else round(float(percent) * fund_bn * 10, 2)}


def currency_effect(weights: np.ndarray, returns: np.ndarray, fund_bn: float | None) -> dict:
    """Static unhedged weights in percent of the fund. No extrapolation of missing FX moves."""
    valid = np.isfinite(returns) & (weights > 0)
    impact = float(weights[valid] @ returns[valid]) / 100 if valid.any() else np.nan
    return {**fund_impact(impact, fund_bn), "covered_weight": round(float(weights[valid].sum()), 4),
            "covered_share": round(float(weights[valid].sum() / weights.sum()), 4)}


@dataclass
class Portfolio:
    share: np.ndarray          # each country's part of the entered weight; sums to 1
    hhi: float                 # sum of squared shares
    effective: float           # 1 / hhi
    top3: float                # share of the three largest
    score: float               # exposure-weighted score over scored countries, NaN if none
    scored_share: float        # part of the entered weight that has a score
    contribution: np.ndarray   # points of the weighted score; sums to score, NaN where not scored
    risk_share: np.ndarray     # contribution / score; sums to 1


def analyse(weights: np.ndarray, scores: np.ndarray) -> Portfolio:
    weights, scores = np.asarray(weights, float), np.asarray(scores, float)
    if (weights < 0).any() or weights.sum() <= 0:
        raise ValueError("Weights must not be negative, and at least one must be positive")
    share = weights / weights.sum()
    hhi = float((share ** 2).sum())
    have = ~np.isnan(scores)
    scored = float(share[have].sum())
    if scored > 0:
        contribution = np.where(have, share * np.where(have, scores, 0) / scored, np.nan)
        score = float(np.nansum(contribution))
    else:
        contribution, score = np.full(len(share), np.nan), np.nan
    risk = contribution / score if score > 0 else np.full(len(share), np.nan)
    return Portfolio(share, hhi, 1 / hhi, float(np.sort(share)[-3:].sum()), score, scored, contribution, risk)
