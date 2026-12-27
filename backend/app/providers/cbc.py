"""Central Bank of the Republic of China (Taiwan), no key, Open Government Data License v1.0.

The World Bank, the BIS and the ECB cover Taiwan only in part, so the bank's own files fill the gaps. This module returns
raw amounts. The ratios for the risk model are worked out in derive.py, as the World Bank defines them elsewhere.
"""
from __future__ import annotations

import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, timedelta

import pandas as pd

from ..http import FetchError, Http
from .base import frame, table

NAME = "Taiwan central bank"
ONLY = "TWN"
FILES = "https://www.cbc.gov.tw/public/data/OpenData/"
PAGES = "https://www.cbc.gov.tw/en/"
DAYS = 120   # of daily exchange rates, as many as the ECB file holds
CHANGE = re.compile(r'"EFFECTIVE DATE OF CHANGE"><span>(\d{4}/\d{1,2}/\d{1,2})</span></td>\s*<td data-th="DISCOUNT"><span>([\d.]+)</span>')


def month_end(year: int, month: int) -> date:
    return date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)


def reserves(body: bytes, today: date) -> list[tuple]:
    """Foreign exchange reserves without gold, US$ billion. October is written 2003.1 because its zero was lost."""
    out = []
    for r in table(body):
        year, _, month = r["日期"].partition(".")
        out.append(("reserves_usd", month_end(int(year), 10 if month == "1" else int(month)), float(r["金額"]) * 1e9))
    return out


def rate(body: bytes, today: date) -> list[tuple]:
    """Closing rate between banks, New Taiwan dollars per US dollar."""
    days = [(pd.Timestamp(r["日期"]).date(), float(r["NTD/USD"])) for r in table(body)]
    return [("ecb_fx_usd", d, v) for d, v in days if v > 0 and today - timedelta(days=DAYS) <= d <= today]


def policy(monthly: bytes, changes: bytes, today: date) -> list[tuple]:
    """Discount rate at each month's end, % per year. The monthly file runs about two months late, so the months after it
    come from the bank's list of changes: the rate in force on the last day."""
    data = json.loads(monthly)["data"]
    if data["structure"]["Table1"][0]["data"] != "Discount rate":
        raise ValueError("the first column is not the discount rate")
    rates = {month_end(int(r[0][:4]), int(r[0][5:])): float(r[1]) for r in data["dataSets"]
             if int(r[0][:4]) >= 2004 and r[1] not in ("", "-")}
    steps = sorted((date(*map(int, day.split("/"))), float(v)) for day, v in CHANGE.findall(changes.decode("utf-8")))
    in_force = lambda day: [v for since, v in steps if since <= day][-1]
    end = max(rates)
    if abs(in_force(end) - rates[end]) > 0.006:   # the file rounds to two decimals
        raise ValueError("the monthly rates and the list of changes disagree")
    while (end := month_end(end.year + end.month // 12, end.month % 12 + 1)) <= today:
        rates[end] = in_force(end)
    return [("policy_rate", day, v) for day, v in sorted(rates.items())]


def balance(body: bytes, today: date) -> list[tuple]:
    """Yearly balance of payments, US$ million."""
    out = []
    for r in table(body):
        end = date(int(r["期間"]), 12, 31)
        goods_out, goods_in, services_out, services_in, income_in, income_out = (float(r[f"經常帳-{k}"]) * 1e6 for k in (
            "商品：收入（出口）", "商品：支出（進口）", "服務：收入（出口）", "服務：支出（進口）", "初次所得：收入", "初次所得：支出"))
        out += [("exports_usd", end, goods_out + services_out), ("imports_income_usd", end, goods_in + services_in + income_out),
                ("primary_income_usd", end, income_in - income_out)]
    return out


def cells(body: bytes) -> dict[str, str]:
    """Cell name -> text for the first sheet of an .xlsx file, which is a zip of XML files."""
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        texts = ["".join(t.text or "" for t in s.iterfind(".//{*}t")) for s in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    out = {}
    for c in sheet.iterfind(".//{*}c"):
        value = c.findtext("{*}v")
        if value is not None:
            out[c.attrib["r"]] = texts[int(value)] if c.attrib.get("t") == "s" else value
    return out


def debt(body: bytes, today: date) -> list[tuple]:
    """External debt at the end of each year by original maturity, US$ million."""
    sheet = cells(body)
    heads = {k: v.strip() for k, v in sheet.items() if re.fullmatch(r"[A-Z]\d", k)}   # rows 1 to 9
    if "In millions of US dollars" not in heads.values():
        raise ValueError("the unit has changed")
    # Exactly one column each, or this fails.
    [c_total], [c_long], [c_short] = ([k[0] for k, v in heads.items() if v == name]
                                      for name in ("Total external debt", "Long-term", "Short-term"))
    out = []
    for name, value in sheet.items():
        if name[0] == "A" and re.fullmatch(r"(19|20)\d\d", value):
            total, long, short = (float(sheet[f"{column}{name[1:]}"]) for column in (c_total, c_long, c_short))
            if abs(total - long - short) > 2:
                raise ValueError(f"long-term and short-term debt do not add up in {value}")
            end = date(int(value), 12, 31)
            out += [("external_debt_usd", end, total * 1e6), ("short_term_debt_usd", end, short * 1e6)]
    return out


def shares(body: bytes, today: date) -> list[tuple]:
    """The exchange's price index, monthly average. Dividends are not included."""
    return [("taiex_average", month_end(int(r["月"][:4]), int(r["月"][5:])), float(r["加權平均股價指數-原始值"])) for r in table(body)
            if int(r["月"][:4]) >= 2005 and r["加權平均股價指數-原始值"] not in ("", "-")]


# addresses, how to read them, frequency, unit, what it is called, page to show to people
SOURCES = [
    ([FILES + "WebF3.csv"], reserves, "M", "current USD", "Foreign exchange reserves", PAGES + "lp-699-2.html"),
    ([FILES + "外匯局/FTDOpenData015.csv"], rate, "D", "local currency per USD", "Interbank closing rate, NT$/US$", PAGES + "lp-700-2.html"),
    (["https://cpx.cbc.gov.tw/API/DataAPI/Get?FileName=EG2AM01en", PAGES + "lp-695-2.html"], policy, "M", "% per year",
     "Discount rate (EG2AM01)", PAGES + "lp-695-2.html"),
    ([FILES + "經研處/BPQ2Y01.csv"], balance, "A", "current USD", "Balance of payments (BPQ2Y01)", PAGES + "cp-512-2070-5E016-2.html"),
    (["https://www.cbc.gov.tw/Public/Data/economic/statistics/bop/english/hist_eDebt1.xlsx"], debt, "A", "current USD",
     "External debt (table A1)", PAGES + "cp-515-30006-89479-2.html"),
    ([FILES + "經研處/EG27M01.csv"], shares, "M", "index, monthly average", "TAIEX price index, monthly average (EG27M01)",
     "https://data.gov.tw/en/datasets/10804"),
]


def fetch(countries, http: Http, today: date | None = None):
    today = today or date.today()
    rows, errors = [], []
    for urls, read, freq, unit, title, page in SOURCES:
        try:
            values = read(*(http.get_bytes(u) for u in urls), today)
            if not values:
                raise FetchError("no data returned")
            rows += [{"country": ONLY, "series": series, "obs_date": when, "value": value, "unit": unit, "freq": freq, "source": NAME,
                      "source_series": title, "source_url": page, "published_at": None, "is_projection": False}
                     for series, when, value in values]
            continue
        except FetchError as e:
            errors.append(f"{title}: {e}")
        except (ValueError, KeyError, TypeError, IndexError, UnicodeDecodeError, ET.ParseError, zipfile.BadZipFile) as e:
            errors.append(f"{title}: unexpected response format ({type(e).__name__}: {e})"[:200])
        for u in urls:
            http.forget(u)
    return frame(rows), errors
