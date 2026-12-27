"""Taiwan Stock Exchange, no key. Context only, never part of a score.

The exchange forbids automated downloads from its website, except for what it offers through the government's open data
platform. So this module asks for exactly the addresses listed there and nothing else. They hold the current month of the
index and the latest day of share prices, which is why store.py keeps earlier values.
"""
from __future__ import annotations

from datetime import date

from ..http import FetchError, Http
from .base import frame, table

NAME = "Taiwan Stock Exchange"
ONLY = "TWN"
SITE = "https://www.twse.com.tw/"
RETURN_INDEX = SITE + "indicesReport/MFI94U?response=open_data"
PRICE_INDEX = SITE + "indicesReport/MI_5MINS_HIST?response=open_data"
PRICES = SITE + "exchangeReport/STOCK_DAY_ALL?response=open_data"
COMPANIES = "https://mopsfin.twse.com.tw/opendata/t187ap03_L.csv"
CHIPS = "24"      # the exchange's industry code for semiconductors
TSMC = "2330"


def day(text: str) -> date:
    """1151224 is 24 December 2026: years count from 1912."""
    return date(int(text[:-4]) + 1911, int(text[-4:-2]), int(text[-2:]))


def index(body: bytes, column: str, series: str) -> list[tuple]:
    rows = table(body)
    first = next(iter(rows[0]))
    return [(series, day(r[first]), float(r[column].replace(",", "")), "index") for r in rows]


def concentration(prices: bytes, companies: bytes) -> tuple[list[tuple], int, int]:
    """Market value is price times shares issued, for every listed company. Funds and warrants are not companies."""
    rows = table(prices)
    close = {r["證券代號"]: float(r["收盤價"].replace(",", "")) for r in rows if r["收盤價"].replace(",", "").replace(".", "").isdigit()}
    listed = table(companies)
    shares = next(h for h in listed[0] if h.startswith("已發行普通股數"))
    value = {r["公司代號"]: (r["產業別"], close[r["公司代號"]] * float(r[shares])) for r in listed if r["公司代號"] in close}
    total = sum(v for _, v in value.values())
    when = day(rows[0]["日期"])
    return [("chip_share", when, sum(v for code, v in value.values() if code == CHIPS) / total * 100, "% of listed market value"),
            ("tsmc_share", when, value[TSMC][1] / total * 100, "% of listed market value"),
            ("tsmc_close", when, close[TSMC], "NT$ per share")], len(value), len(listed)


def fetch(countries, http: Http):
    http.min_interval = max(http.min_interval, 3)   # the site slows down callers who ask more often
    rows, errors = [], []

    def add(values: list[tuple], title: str, page: str):
        rows.extend({"country": ONLY, "series": series, "obs_date": when, "value": value, "unit": unit, "freq": "D", "source": NAME,
                     "source_series": title, "source_url": page, "published_at": when, "is_projection": False}
                    for series, when, value, unit in values)

    def attempt(title: str, page: str, read, *urls: str):
        try:
            add(*read(*(http.get_bytes(u) for u in urls)), page)
        except FetchError as e:
            errors.append(f"{title}: {e}")
        except (ValueError, KeyError, TypeError, IndexError, StopIteration, ZeroDivisionError, UnicodeDecodeError) as e:
            errors.append(f"{title}: unexpected response format ({type(e).__name__})")
        else:
            return
        for u in urls:
            http.forget(u)

    def shares(prices, companies):
        values, priced, listed = concentration(prices, companies)
        return values, f"Closing price × shares issued, {priced:,} of {listed:,} listed companies (calculated)"

    attempt("TAIEX total return index", "https://data.gov.tw/en/datasets/11871",
            lambda b: (index(b, "發行量加權股價報酬指數", "taiex_return"), "TAIEX total return index"), RETURN_INDEX)
    attempt("TAIEX price index", "https://data.gov.tw/en/datasets/11755",
            lambda b: (index(b, "收盤指數", "taiex"), "TAIEX price index, close"), PRICE_INDEX)
    attempt("Share prices", "https://data.gov.tw/en/datasets/11549", shares, PRICES, COMPANIES)
    return frame(rows), errors
