"""Scenario maths. Pure functions. Illustrative sensitivities, not forecasts.

An impact is a % change in the USD value of a holding. A country without the input a
scenario needs gets NaN ("not estimated"), never zero.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

ASSUMED_RANGE = 0.5   # an assumed sensitivity is shown +/- 50%
Z = 1.96              # an estimated slope is shown +/- 1.96 standard errors


@dataclass
class Impact:
    impact: np.ndarray
    end_a: np.ndarray   # every sensitivity at its lower value
    end_b: np.ndarray   # every sensitivity at its higher value

    @property
    def low(self) -> np.ndarray:
        return np.minimum(self.end_a, self.end_b)

    @property
    def high(self) -> np.ndarray:
        return np.maximum(self.end_a, self.end_b)


def tilt_factor(score: float, tilt: float) -> float:
    """1 for a category score of 50, 1 - tilt for a score of 0, 1 + tilt for a score of 100."""
    return 1 + tilt * (score - 50) / 50


def one(kind: str, p: dict[str, float], x: dict) -> tuple[float, float, float]:
    if kind in ("dollar_beta", "share_beta", "spillover"):
        size = p["shock"] if kind == "dollar_beta" else -p["shock"]   # the shock is a rise of the dollar, or a fall of shares
        ends = [(x["beta"] + k * Z * x["se"]) * size for k in (0, -1, 1)]
    elif kind in ("worst_fall", "replay"):
        ends = [x["value"] * p["shock"] / 100] * 3
    elif kind == "fuel_trade":
        ends = [x["value"] * p["shock"] / 100 * p["sensitivity"] * k for k in (1, 1 - ASSUMED_RANGE, 1 + ASSUMED_RANGE)]
    elif kind == "tilted":
        ends = [-p["shock"] * p["sensitivity"] * tilt_factor(x["value"], p["tilt"]) * k
                for k in (1, 1 - ASSUMED_RANGE, 1 + ASSUMED_RANGE)]
    else:
        raise ValueError(f"Unknown scenario kind '{kind}'")
    # An unleveraged holding cannot lose more than everything.
    return tuple(max(e, -100.0) for e in ends)


def run(kind: str, params: dict[str, float], inputs: list[dict | None]) -> Impact:
    rows = [(np.nan,) * 3 if x is None else one(kind, params, x) for x in inputs]
    return Impact(*(np.array(c, float) for c in zip(*rows)))


def portfolio_impact(weights: np.ndarray, r: Impact) -> dict[str, float]:
    """Change in % of the whole portfolio. Weights are in % of the portfolio.

    The range moves every country's sensitivity the same way at once. For an assumed sensitivity
    that is exact, because it is one number shared by all. For estimated slopes it is deliberately
    wide, because their errors would partly cancel.
    """
    have = ~np.isnan(r.impact) & (weights > 0)
    if not have.any():
        return {"impact": np.nan, "low": np.nan, "high": np.nan, "estimated_share": 0.0}
    mid, a, b = (float((weights[have] * v[have]).sum() / 100) for v in (r.impact, r.end_a, r.end_b))
    return {"impact": mid, "low": min(a, b), "high": max(a, b),
            "estimated_share": float(weights[have].sum() / weights.sum())}
