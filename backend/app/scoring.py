"""The risk maths. Pure functions over arrays: no files, database or clock.

Shapes: N = rows to score (a country on a date), I = indicators, C = categories.
Missing values are NaN throughout.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

EPS = 1e-9


def normalise(values: np.ndarray, points: list) -> np.ndarray:
    """Map raw values to 0-100 along a piecewise-linear curve, flat beyond its ends."""
    xs, ys = zip(*points)
    values = np.asarray(values, dtype=float)
    return np.where(np.isnan(values), np.nan, np.interp(values, xs, ys))


@dataclass
class Result:
    score: np.ndarray             # [N]    overall score, NaN if coverage is too low
    categories: np.ndarray        # [N, C] category scores, NaN if not scored
    contributions: np.ndarray     # [N, I] points added to the score; rows sum to score
    effective_weights: np.ndarray  # [N, I] weights after missing data drops out; rows sum to 1
    coverage: np.ndarray          # [N]    share of model weight backed by data
    low: np.ndarray               # [N]    score if everything missing were 0
    high: np.ndarray              # [N]    score if everything missing were 100


def score(norm: np.ndarray, category_index: np.ndarray, indicator_weights: np.ndarray,
          category_weights: np.ndarray, min_category: float, min_total: float) -> Result:
    norm = np.atleast_2d(np.asarray(norm, dtype=float))
    n_cat = len(category_weights)
    member = np.eye(n_cat)[category_index]                      # [I, C]
    category_weights = np.asarray(category_weights, float) / np.sum(category_weights)

    have = ~np.isnan(norm)
    filled = np.where(have, norm, 0.0)
    weight_here = have * indicator_weights                      # [N, I]
    cat_total = indicator_weights @ member                      # [C]
    cat_here = weight_here @ member                             # [N, C]
    scored = (cat_here / cat_total) >= min_category - EPS
    scored &= cat_here > 0

    with np.errstate(divide="ignore", invalid="ignore"):
        cat_score = np.where(scored, (filled * weight_here) @ member / cat_here, np.nan)
        cat_eff = scored * category_weights
        total = cat_eff.sum(axis=1, keepdims=True)
        cat_eff = np.where(total > 0, cat_eff / total, 0.0)
        within = np.where(cat_here[:, category_index] > 0, weight_here / cat_here[:, category_index], 0.0)
    effective = cat_eff[:, category_index] * within

    # Indicators in an unscored category do not count as covered.
    used = weight_here / cat_total[category_index] * category_weights[category_index] * scored[:, category_index]
    coverage = used.sum(axis=1)
    low = (used * filled).sum(axis=1)
    high = low + 100 * (1 - coverage)

    ok = coverage >= min_total - EPS
    contributions = np.where(ok[:, None], effective * filled, np.nan)
    return Result(np.where(ok, contributions.sum(axis=1), np.nan), cat_score, contributions,
                  effective, coverage, low, high)


def ranks(scores: np.ndarray) -> np.ndarray:
    """1 = highest risk. Unscored rows get NaN. Ties share the better rank."""
    scores = np.asarray(scores, float)
    out = np.array([1 + np.sum(scores > s) for s in scores], dtype=float)
    return np.where(np.isnan(scores), np.nan, out)


def weight_sensitivity(norm: np.ndarray, category_index, indicator_weights, category_weights,
                       min_category: float, min_total: float, draws: int = 1000,
                       spread: float = 0.5, seed: int = 7, ranked: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Re-score with every weight multiplied by a random factor in [1-spread, 1+spread].
    `ranked` marks the rows that compete for a rank; the others get a score range only."""
    # Decide what is scoreable once, with the model's own weights, so a random draw
    # cannot add or drop a category or a country.
    base = score(norm, category_index, indicator_weights, category_weights, min_category, min_total)
    usable = ~np.isnan(base.categories)[:, category_index] & ~np.isnan(base.score)[:, None]
    norm = np.where(usable, norm, np.nan)
    if np.isnan(base.score).all():
        nothing = np.full(len(norm), np.nan)
        return dict.fromkeys(["score_low", "score_high", "rank_low", "rank_high"], nothing)

    rng = np.random.default_rng(seed)
    scores = np.empty((draws, len(norm)))
    rank = np.empty_like(scores)
    for k in range(draws):
        iw = indicator_weights * rng.uniform(1 - spread, 1 + spread, len(indicator_weights))
        cw = category_weights * rng.uniform(1 - spread, 1 + spread, len(category_weights))
        drawn = score(norm, category_index, iw, cw, 0, 0).score
        scores[k] = np.where(np.isnan(base.score), np.nan, drawn)
        rank[k] = ranks(scores[k] if ranked is None else np.where(ranked, scores[k], np.nan))
    return {
        "score_low": np.percentile(scores, 5, axis=0), "score_high": np.percentile(scores, 95, axis=0),
        "rank_low": np.percentile(rank, 5, axis=0), "rank_high": np.percentile(rank, 95, axis=0),
    }


def percentile_normalise(norm: np.ndarray) -> np.ndarray:
    """Alternative normalisation: each country's percentile among its peers (0-100, ties averaged)."""
    out = np.full_like(norm, np.nan)
    for j in range(norm.shape[1]):
        col = norm[:, j]
        have = ~np.isnan(col)
        n = have.sum()
        if n < 2:
            continue
        v = col[have]
        out[have, j] = [(np.sum(v < x) + (np.sum(v == x) - 1) / 2) / (n - 1) * 100 for x in v]
    return out


def spearman(a: np.ndarray, b: np.ndarray) -> float | None:
    """Rank correlation, ties averaged."""
    ok = ~(np.isnan(a) | np.isnan(b))
    if ok.sum() < 3:
        return None
    r = [np.array([np.sum(x < v) + (np.sum(x == v) - 1) / 2 for v in x]) for x in (a[ok], b[ok])]
    if r[0].std() == 0 or r[1].std() == 0:
        return None
    return float(np.corrcoef(*r)[0, 1])
