"""The three funds that can be analysed: CalPERS' disclosed shares, an index fund, and the visitor's own mix. Pure.

Whatever is held, the results are worked out by the same code. What differs is where the weights come from, and every answer
carries that in `basis`: the source, its date, what is assumed and what is missing. An estimate is never called a holding.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import Country, Place
from .facts import number
from .summary import dollars, long_date, names as listed

MODES = ("calpers", "benchmark", "own")
OTHER = Place("", "Not placed in a country")
STAND_IN = ("For volatility and the stress tests, one fund stands in for all shares of a market, and its companies differ from the ones held. "
            "The Taiwan fund holds far less TSMC, because its index limits single companies.")


@dataclass
class Mix:
    mode: str
    places: list[Country | Place]    # one for each weight: the covered markets first, in their usual order, then the others
    weights: np.ndarray              # % of the whole fund
    fund_bn: float | None            # US$ billion
    whole: str                       # what 100% stands for, for use inside a sentence
    shares: bool                     # known to hold shares, so tests for bonds do not apply
    basis: dict


def arrange(weights: dict[str, float], covered: list[Country], known: dict[str, Place]) -> tuple[list, np.ndarray]:
    """Weights by three-letter code -> the covered markets, then every other market that is held, then what has no known country."""
    codes = {c.iso3 for c in covered}
    places = [*covered, *(known[c] for c, w in weights.items() if c in known and c not in codes and w > 0)]
    held = [weights.get(p.iso3, 0.0) for p in places]
    lost = sum(w for c, w in weights.items() if c not in codes and c not in known)
    return (places, np.array(held)) if lost <= 0 else ([*places, OTHER], np.array([*held, lost]))


# ---- CalPERS' own shares -----------------------------------------------------------------------

def emerging(d: dict, scheme) -> pd.DataFrame:
    """The lines of CalPERS' list that belong to a market on this list of emerging markets. `d` is config.calpers()."""
    h = d["holdings"]
    return h[[scheme.emerging(code) for code in h["country"]]]


def public_equity(d: dict) -> dict:
    """The total of all public equity on the date of the list."""
    return next(x for x in d["public_equity"] if x["as_of"] == d["list"]["as_of"])


def age(day: str, today: pd.Timestamp) -> str:
    months = round((today - pd.Timestamp(day)).days / 30.44)
    return f"{months} months old" if months > 1 else "about a month old"


def disclosed(d: dict, scheme, other, covered: list[Country], known: dict[str, Place], today: pd.Timestamp) -> Mix:
    """In % of all public equity. `other` is the second list of emerging markets, to say what it would add."""
    every, held, whole, day = d["holdings"], emerging(d, scheme), public_equity(d), d["list"]["as_of"]
    paper, book = (d["documents"][x["document"]] for x in (d["list"], whole))
    by_country = lambda rows: rows.groupby("country")["value"].sum().sort_values(ascending=False) / 1e6
    places, weights = arrange((by_country(held) / whole["value"] * 100).to_dict(), covered, known)
    more = by_country(emerging(d, other)).drop(held["country"].unique(), errors="ignore")
    lost, pages = every[every["country"] == ""], [n for part in d["list"]["parts"] for n in part["pages"]]
    assumptions = [
        f"The results treat the shares as if they were still held today. The list is {age(day, today)}, and CalPERS trades every day.",
        "CalPERS prints a name, a number of shares and a value. The country and the industry come from this project, which matched each line "
        "with what index funds filed for the same day.",
        f"Emerging means on {scheme.name}'s list, because CalPERS measures its public equity against a FTSE index."
        + (f" {other.name}'s list would add {listed([f'{known[c].name} (${dollars(v)})' for c, v in more.items()])}." if len(more) else ""), STAND_IN]
    limits = ["Futures and swaps are not counted. The report lists some on emerging market shares, without a country or a size in dollars."]
    if len(lost):
        limits.insert(0, f"Securities worth ${dollars(lost['value'].sum() / 1e6)}, {number(lost['value'].sum() / every['value'].sum() * 100)}% of the whole "
                         f"international list, could not be placed in a country. The largest is {lost.loc[lost['value'].idxmax(), 'name'].title()}.")
    return Mix("calpers", places, weights, whole["value"] / 1000, "all public equity", True, {
        "name": "CalPERS' disclosed shares", "status": "Actual holdings, published by CalPERS",
        "what": "The emerging market shares in the list of securities that CalPERS published for its main pension fund, the Public Employees' "
                f"Retirement Fund. The list is for {long_date(day)}.",
        "source": paper["title"], "url": paper["url"], "pages": f"{min(pages)} to {max(pages)}", "as_of": day,
        "size": f"Percentages are of all public equity: ${dollars(whole['value'])} on the same day ({book['title']}, page {whole['page']}).",
        "assumptions": assumptions, "limits": limits})


# ---- an index fund -----------------------------------------------------------------------------

def index_fund(weights: dict[str, float], filed: dict, name: str, d: dict, size_bn: float | None, covered: list[Country], known: dict[str, Place]) -> Mix:
    """`filed` has the date and the address of the document with the weights. Unless a size is given, the fund is as large as CalPERS'
    four portfolios that hold only emerging market shares."""
    four = d["portfolios"]
    published = sum(p["value"] for p in four["rows"]) / 1000
    places, held = arrange(weights, covered, known)
    lost = held[-1] if places[-1] is OTHER else 0.0
    return Mix("benchmark", places, held, size_bn or published, "the portfolio", True, {
        "name": "Index fund stand-in", "status": "Estimate, not CalPERS' holdings",
        "what": f"The country weights of the {name}, which follows FTSE's emerging market index. They are for {long_date(filed['date'])}.",
        "source": f"SEC Form N-PORT, {name}", "url": filed["url"], "pages": None, "as_of": filed["date"],
        "size": f"${number(published, 2)} billion is what CalPERS' four dedicated emerging market portfolios were worth on {long_date(four['as_of'])}. "
                "You can change the size.",
        "assumptions": ["CalPERS does not publish what those four portfolios hold, or in which countries. This shows an index portfolio instead.",
                        "CalPERS' own benchmark is a customised FTSE index. Its weights are not public and can differ from this fund's.",
                        "The volatility and the stress tests apply the newest weights to earlier years, when the fund itself held others.", STAND_IN],
        "limits": [] if lost < 0.05 else [f"Shares that trade in New York and are filed without a home country, {number(lost)}% of the fund, are not placed. "
                                          "Most belong to Chinese companies."]})


# ---- the visitor's own -------------------------------------------------------------------------

def own(weights: dict[str, float], size_bn: float | None, covered: list[Country]) -> Mix:
    return Mix("own", *arrange(weights, covered, {}), size_bn, "the whole fund", False, {
        "name": "Your own mix", "status": "Hypothetical", "what": "Weights entered in this browser, in percent of the whole fund.",
        "source": None, "url": None, "pages": None, "as_of": None, "size": None, "assumptions": [], "limits": []})
