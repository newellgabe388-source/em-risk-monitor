"""Taiwan's Ministry of Finance, customs statistics, no key, Open Government Data License v1.0.

The goods trade by SITC section gives fuel's share on the same definition the World Bank uses for the other markets.
"""
from __future__ import annotations

import re
from datetime import date

from ..http import FetchError, Http
from .base import frame, table
from .cbc import month_end

NAME = "Taiwan finance ministry"
ONLY = "TWN"
QUERY = "https://web02.mof.gov.tw/njswww/webMain.aspx?sys=220&ym=9000&kind=21&type=4&cycle=41&outmode=12&compmode=00&outkind=1&fld0=1&utf=1"
SECTIONS = QUERY + "&funid=i8151&codlst0=11&codspc1=0,2,12,1,15,1,25,1,30,1,34,1,44,1,55,1,70,1,80,1,"
GOODS = QUERY + "&funid=i8121&codlst0=1101111010100011110111100111110110100"


def period(text: str) -> tuple[date, str] | None:
    """Years count from 1912: 115年 11月 is November 2026. None for a year that is not complete, such as 115年 (1~11月)."""
    if m := re.fullmatch(r"(\d+)年", text.strip()):
        return date(int(m[1]) + 1911, 12, 31), "A"
    if m := re.fullmatch(r"(\d+)年\s*(\d+)月", text.strip()):
        return month_end(int(m[1]) + 1911, int(m[2])), "M"
    return None


def rows_of(body: bytes, wanted: dict[str, str]) -> list[tuple[date, str, dict[str, float]]]:
    """`wanted` maps our name to the end of a column heading. Each must match exactly one column."""
    rows = table(body)
    heads = list(rows[0])
    column = {}
    for name, ending in wanted.items():
        (column[name],) = [h for h in heads if h.replace("\u3000", " ").endswith(ending)]
    out = []
    for r in rows:
        if when := period(r[heads[0]]):
            out.append((*when, {name: float(r[h]) for name, h in column.items()}))
    return out


def sections(body: bytes) -> list[tuple]:
    """Yearly goods trade in US$ and the share of fuels, SITC section 3, in it."""
    out = []
    for when, freq, v in rows_of(body, {"out": "出口/ 總計", "fuel_out": "出口/ 3 礦物性燃料潤滑油及有關材料",
                                        "in": "進口/ 總計", "fuel_in": "進口/ 3 礦物性燃料潤滑油及有關材料"}):
        if freq == "A":   # the file is in thousands of dollars
            out += [("goods_exports", when, v["out"] * 1e3, freq, "current USD"), ("goods_imports", when, v["in"] * 1e3, freq, "current USD"),
                    ("fuel_export_share", when, v["fuel_out"] / v["out"] * 100, freq, "% of goods exports"),
                    ("fuel_import_share", when, v["fuel_in"] / v["in"] * 100, freq, "% of goods imports")]
    return out


def goods(body: bytes) -> list[tuple]:
    """Monthly goods exports, and the part that is electronic components or computer, communication and audio-video equipment."""
    out = []
    for when, freq, v in rows_of(body, {"all": "總計", "parts": "(1)電子零組件", "devices": "(4)資通與視聽產品"}):
        if freq == "M" and when.year >= 2019:   # the file is in millions of dollars
            out += [("exports_month_usd", when, v["all"] * 1e6, freq, "current USD"),
                    ("tech_exports_month_usd", when, (v["parts"] + v["devices"]) * 1e6, freq, "current USD")]
    return out


def fetch(countries, http: Http):
    rows, errors = [], []
    for url, read, title, page in ((SECTIONS, sections, "Goods trade by SITC section", "https://data.gov.tw/en/datasets/8382"),
                                   (GOODS, goods, "Exports by main commodity", "https://data.gov.tw/en/datasets/8380")):
        try:
            values = read(http.get_bytes(url))
            if not values:
                raise FetchError("no data returned")
            rows += [{"country": ONLY, "series": series, "obs_date": when, "value": value, "unit": unit, "freq": freq, "source": NAME,
                      "source_series": title, "source_url": page, "published_at": None, "is_projection": False}
                     for series, when, value, freq, unit in values]
        except FetchError as e:
            http.forget(url)
            errors.append(f"{title}: {e}")
        except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, UnicodeDecodeError) as e:
            http.forget(url)
            errors.append(f"{title}: unexpected response format ({type(e).__name__})")
    return frame(rows), errors
