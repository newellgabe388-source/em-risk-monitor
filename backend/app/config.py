"""Load and validate the YAML configuration."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def data_dir() -> Path:
    path = Path(os.environ.get("DATA_DIR") or "data")
    path = path if path.is_absolute() else ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass(frozen=True)
class Country:
    iso3: str
    iso2: str
    iso_n3: str
    name: str
    region: str
    currency: str
    fx_note: str | None = None


@dataclass(frozen=True)
class Indicator:
    id: str
    name: str
    unit: str
    weight: float
    points: list
    max_age_days: int
    direction: str
    why: str
    category: str
    connected: bool = True


@dataclass(frozen=True)
class Category:
    id: str
    name: str
    weight: float


@dataclass(frozen=True)
class Model:
    categories: list[Category]
    indicators: list[Indicator]
    bands: list[dict]
    min_category_coverage: float
    min_total_coverage: float
    history_start: str

    @property
    def category_index(self) -> np.ndarray:
        order = {c.id: k for k, c in enumerate(self.categories)}
        return np.array([order[i.category] for i in self.indicators])

    @property
    def indicator_weights(self) -> np.ndarray:
        return np.array([i.weight for i in self.indicators], dtype=float)

    @property
    def category_weights(self) -> np.ndarray:
        return np.array([c.weight for c in self.categories], dtype=float)

    def band(self, score: float | None) -> str | None:
        if score is None:
            return None
        return next((b["label"] for b in self.bands if score < b["max"]), self.bands[-1]["label"])


def parse_model(raw: dict) -> Model:
    categories, indicators = [], []
    for c in raw["categories"]:
        categories.append(Category(c["id"], c["name"], float(c["weight"])))
        total = sum(i["weight"] for i in c["indicators"])
        if abs(total - 1) > 1e-6:
            raise ValueError(f"Indicator weights in '{c['id']}' sum to {total:.3f}, expected 1")
        for i in c["indicators"]:
            xs = [p[0] for p in i["points"]]
            ys = [p[1] for p in i["points"]]
            if len(xs) < 2 or any(b <= a for a, b in zip(xs, xs[1:])):
                raise ValueError(f"'{i['id']}': points must have increasing values")
            if min(ys) < 0 or max(ys) > 100:
                raise ValueError(f"'{i['id']}': scores must be between 0 and 100")
            indicators.append(Indicator(category=c["id"], **i))
    total = sum(c.weight for c in categories)
    if abs(total - 1) > 1e-6:
        raise ValueError(f"Category weights sum to {total:.3f}, expected 1")
    ids = [i.id for i in indicators]
    if len(set(ids)) != len(ids):
        raise ValueError("Indicator ids must be unique")
    return Model(categories, indicators, raw["bands"], **raw["rules"])


@lru_cache
def model() -> Model:
    return parse_model(yaml.safe_load((ROOT / "config" / "risk_model.yaml").read_text()))


KINDS = {"dollar_beta": {"shock"}, "worst_fall": {"shock"}, "fuel_trade": {"shock", "sensitivity"},
         "tilted": {"shock", "sensitivity", "tilt"}}


def parse_scenarios(raw: dict, categories: set[str]) -> list[dict]:
    for s in raw["scenarios"]:
        if set(s["params"]) != KINDS[s["kind"]]:
            raise ValueError(f"Scenario '{s['id']}' needs exactly these params: {sorted(KINDS[s['kind']])}")
        if s["kind"] == "tilted" and s.get("category") not in categories:
            raise ValueError(f"Scenario '{s['id']}' needs a valid category")
        for name, p in s["params"].items():
            default, low, high = p["values"]
            if not low <= default <= high:
                raise ValueError(f"Scenario '{s['id']}': default {name} is outside its limits")
    return raw["scenarios"]


@lru_cache
def scenarios() -> list[dict]:
    raw = yaml.safe_load((ROOT / "config" / "scenarios.yaml").read_text())
    return parse_scenarios(raw, {c.id for c in model().categories})


@lru_cache
def news() -> dict:
    return yaml.safe_load((ROOT / "config" / "news.yaml").read_text(encoding="utf-8"))


@lru_cache
def countries() -> list[Country]:
    raw = yaml.safe_load((ROOT / "config" / "countries.yaml").read_text())["countries"]
    return [Country(**c) for c in raw]
