"""Portfolio maths. Pure functions over arrays, one entry per country, NaN = not scored."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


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
