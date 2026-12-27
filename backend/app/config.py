"""Load and validate the configuration, and CalPERS' published figures in calpers/."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def leftovers(node):
    """Inside {...} YAML ends a text without quotes at a comma. The rest then looks like a name without a value."""
    if isinstance(node, dict):
        yield from (k for k, v in node.items() if v is None and not str(k).isidentifier())
        node = list(node.values())
    if isinstance(node, list):
        for part in node:
            yield from leftovers(part)


def read(*path: str):
    """The content of a settings file. A slip in the YAML names the file and the line."""
    file = ROOT.joinpath(*path)
    try:
        content = yaml.safe_load(file.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ValueError(f"{file.name}: {e}") from None
    if rest := [*leftovers(content)]:
        raise ValueError(f"{file.name}: a text with a comma needs quotes. Without them it lost this part: {rest[0]}")
    return content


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
    data_note: str | None = None                          # how its data differ from the other markets'
    score_note: str | None = None                         # a large risk that the score cannot see
    map_label: list[float] = field(default_factory=lambda: [0, 0, 0, 0])
    sources: dict[str, str] = field(default_factory=dict)   # series -> provider module, where it is not the usual one


@dataclass(frozen=True)
class Indicator:
    id: str
    name: str
    short: str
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
    short: str      # label where space is tight
    covers: str     # what it measures, in a few words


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
        categories.append(Category(c["id"], c["name"], float(c["weight"]), c["short"], c["covers"]))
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
    return parse_model(read("config", "risk_model.yaml"))


@dataclass(frozen=True)
class Listing:
    """How one index provider classifies one market."""
    name: str
    emerging: bool
    since: str | None = None   # only where the change could be confirmed in the provider's own document
    note: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class Scheme:
    """One provider's list of emerging markets, with the document it comes from."""
    id: str
    name: str
    short: str
    document: str
    url: str
    published: str
    checked: str
    markets: dict[str, Listing]

    def emerging(self, iso3: str) -> bool:
        """A market the list does not mention is not emerging: it is developed, frontier or not classified."""
        return iso3 in self.markets and self.markets[iso3].emerging


def parse_classifications(raw: dict, codes: set[str]) -> dict[str, Scheme]:
    """`codes` are the covered markets. Each needs a class from every provider, so none is averaged by accident."""
    out: dict[str, Scheme] = {}
    for p in raw["providers"]:
        classes, notes = {c["id"]: c for c in p["classes"]}, p.get("notes") or {}
        markets: dict[str, Listing] = {}
        for group, members in p["markets"].items():
            if group not in classes:
                raise ValueError(f"classifications.yaml: {p['id']} uses an unknown class '{group}'")
            for iso3 in members:
                if iso3 in markets:
                    raise ValueError(f"classifications.yaml: {p['id']} classifies {iso3} twice")
                n = notes.get(iso3, {})
                markets[iso3] = Listing(classes[group]["name"], classes[group]["emerging"], n.get("since"), n.get("text"),
                                        n.get("url"))
        if missing := codes - set(markets):
            raise ValueError(f"classifications.yaml: {p['id']} has no class for {', '.join(sorted(missing))}")
        if unknown := set(notes) - set(markets):
            raise ValueError(f"classifications.yaml: {p['id']} has notes on unlisted markets: {', '.join(sorted(unknown))}")
        if not any(markets[c].emerging for c in codes):
            raise ValueError(f"classifications.yaml: {p['id']} calls none of the covered markets emerging")
        out[p["id"]] = Scheme(**{k: p[k] for k in ("id", "name", "short", "document", "url", "published", "checked")},
                              markets=markets)
    if raw["default"] not in out:
        raise ValueError(f"classifications.yaml: the default '{raw['default']}' is not one of the providers")
    # The default comes first, so that is the order in which the pages offer them.
    return {raw["default"]: out[raw["default"]], **out}


@lru_cache
def classifications() -> dict[str, Scheme]:
    raw = read("config", "classifications.yaml")
    return parse_classifications(raw, {c.iso3 for c in countries()})


def scheme(name: str | None = None) -> Scheme:
    """The chosen classification, or the default one."""
    every = classifications()
    return every[name] if name else next(iter(every.values()))


@dataclass(frozen=True)
class Place:
    """Any country, covered by the monitor or not."""
    iso3: str
    name: str


def parse_places(raw: dict, covered: list[Country]) -> dict[str, Place]:
    """Two-letter code -> country."""
    if twice := set(raw) & {c.iso2 for c in covered}:
        raise ValueError(f"places.yaml: {', '.join(sorted(twice))} is already in countries.yaml")
    return {c.iso2: Place(c.iso3, c.name) for c in covered} | {code: Place(*p) for code, p in raw.items()}


@lru_cache
def places() -> dict[str, Place]:
    return parse_places(read("config", "places.yaml"), countries())


def parse_equity(raw: dict, codes: set[str], schemes: set[str]) -> dict:
    """A covered market may be missing: its share market is then shown as not available."""
    used = [*raw["markets"].values(), *raw["benchmarks"].values(), raw["company"]["fund"]]
    if unknown := set(used) - set(raw["funds"]):
        raise ValueError(f"equity.yaml: no such fund: {', '.join(sorted(unknown))}")
    if unknown := (set(raw["markets"]) | set(raw["daily"]["markets"]) | {raw["company"]["country"]}) - codes:
        raise ValueError(f"equity.yaml: not in countries.yaml: {', '.join(sorted(unknown))}")
    if set(raw["benchmarks"]) != schemes:
        raise ValueError(f"equity.yaml: benchmarks needs one fund for each list in classifications.yaml: {', '.join(sorted(schemes))}")
    return raw


@lru_cache
def equity() -> dict:
    raw = read("config", "equity.yaml")
    return parse_equity(raw, {c.iso3 for c in countries()}, set(classifications()))


KINDS = {"dollar_beta": {"shock"}, "worst_fall": {"shock"}, "fuel_trade": {"shock", "sensitivity"}, "tilted": {"shock", "sensitivity", "tilt"},
         "share_beta": {"shock"}, "spillover": {"shock"}, "replay": {"shock"}}
ASSETS = {"currency", "bonds", "economy", "shares"}


def parse_scenarios(raw: dict, categories: set[str], codes: set[str]) -> list[dict]:
    for s in raw["scenarios"]:
        if set(s["params"]) != KINDS[s["kind"]]:
            raise ValueError(f"Scenario '{s['id']}' needs exactly these params: {sorted(KINDS[s['kind']])}")
        if s.get("asset") not in ASSETS:
            raise ValueError(f"Scenario '{s['id']}' needs an asset: {', '.join(sorted(ASSETS))}")
        if s["kind"] == "tilted" and s.get("category") not in categories:
            raise ValueError(f"Scenario '{s['id']}' needs a valid category")
        if s["kind"] == "spillover" and s.get("market") not in codes:
            raise ValueError(f"Scenario '{s['id']}' needs a market from countries.yaml")
        if s["kind"] == "replay":
            days = [pd.Timestamp(s[k]) for k in ("start", "end")]
            if not (days[0] < days[1] and all(d.is_month_end for d in days)):
                raise ValueError(f"Scenario '{s['id']}' needs a start and a later end, both the last day of a month")
        for name, p in s["params"].items():
            default, low, high = p["values"]
            if not low <= default <= high:
                raise ValueError(f"Scenario '{s['id']}': default {name} is outside its limits")
    return raw["scenarios"]


@lru_cache
def scenarios() -> list[dict]:
    raw = read("config", "scenarios.yaml")
    return parse_scenarios(raw, {c.id for c in model().categories}, {c.iso3 for c in countries()})


DEVELOPED = "DEV"   # in the holdings file: a company from a developed market whose exact country is not known


def parse_calpers(raw: dict, rules: dict, holdings: pd.DataFrame, fund: pd.DataFrame, codes: set[str], schemes: set[str]) -> dict:
    """Hand-copied figures and the mapped list, checked against the totals that CalPERS prints. See calpers/."""
    entry = rules["lists"][-1]
    used = [entry["document"], raw["benchmark"]["document"], raw["portfolios"]["document"], raw["currencies"]["document"],
            *(x["document"] for x in raw["public_equity"] + raw["largest"])]
    if unknown := set(used) - set(raw["documents"]):
        raise ValueError(f"disclosures.yaml: no such document: {', '.join(sorted(unknown))}")
    if raw["benchmark"]["list"] not in schemes:
        raise ValueError("disclosures.yaml: the benchmark's list is not in classifications.yaml")
    for kind, total in raw["currencies"]["totals"].items():
        if (found := sum(raw["currencies"][kind].values())) != total:
            raise ValueError(f"disclosures.yaml: {kind} by currency add up to {found:,}, the report prints {total:,}")
    if entry["as_of"] not in {x["as_of"] for x in raw["public_equity"]}:
        raise ValueError(f"disclosures.yaml: public_equity needs a value for {entry['as_of']}, the date of the list of securities")
    printed = sum(part["total"] for part in entry["parts"])
    if abs(holdings["value"].sum() - printed) > len(holdings) / 2:   # each line is rounded to a dollar
        raise ValueError(f"The holdings file adds up to {holdings['value'].sum():,}, CalPERS prints {printed:,}. Run make calpers again.")
    if unknown := set(holdings["country"]) - codes - {"", DEVELOPED}:
        raise ValueError(f"The holdings file has countries that are not in places.yaml: {', '.join(sorted(unknown))}")
    if unknown := set(holdings["sector"]) - set(rules["sectors"]) - {""}:
        raise ValueError(f"The holdings file has industries that are not in mapping.yaml: {', '.join(sorted(unknown))}. Run make calpers again.")
    ticker = entry["benchmark"]
    source = rules["funds"][ticker]
    link = f"https://www.sec.gov/Archives/edgar/data/{source['cik']}/{source['filing'].replace('-', '')}/{source['filing']}-index.htm"
    return {**raw, "list": entry, "holdings": holdings, "fund": fund, "currency_of": rules["currencies"],
            "fund_source": {"ticker": ticker, "name": source["name"], "date": fund["date"].iloc[0], "url": link}}


@lru_cache
def calpers() -> dict:
    raw, rules = (read("calpers", name) for name in ("disclosures.yaml", "mapping.yaml"))
    day = rules["lists"][-1]["as_of"]
    tables = [pd.read_csv(ROOT / "calpers" / f"{name}-{day}.csv", keep_default_na=False) for name in ("holdings", "benchmark")]
    return parse_calpers(raw, rules, *tables, {p.iso3 for p in places().values()}, set(classifications()))


def parse_news(raw: dict, factors: set[str], codes: set[str]) -> dict:
    if set(raw["topics"]) != factors:
        raise ValueError(f"news.yaml: topics must be exactly the risk factors {sorted(factors)}")
    if odd := set(raw["names"]) ^ codes:
        raise ValueError(f"news.yaml: names must cover exactly the countries in countries.yaml. In one of the two only: {', '.join(sorted(odd))}")
    if unknown := set(raw["search"]) - set(raw["publishers"]):
        raise ValueError(f"news.yaml: search lists sites that are not publishers: {sorted(unknown)}")
    return raw


@lru_cache
def news() -> dict:
    raw = read("config", "news.yaml")
    return parse_news(raw, {c.id for c in model().categories}, {c.iso3 for c in countries()})


@lru_cache
def countries() -> list[Country]:
    raw = read("config", "countries.yaml")["countries"]
    out = [Country(**c) for c in raw]
    if wrong := [c.name for c in out if len(c.map_label) != 4]:
        raise ValueError(f"countries.yaml: map_label needs four numbers: {', '.join(wrong)}")
    return out


def problem() -> str | None:
    """Load every settings file. What is wrong with them in a sentence, or None."""
    try:
        model(), countries(), classifications(), scenarios(), news(), places(), equity(), calpers()
    except (ValueError, KeyError, TypeError, OSError) as e:
        return f"A settings file has a mistake. {e if type(e) is ValueError else f'{type(e).__name__}: {e}'}"
    return None
