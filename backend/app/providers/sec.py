"""Monthly returns and holdings of funds, from Form N-PORT in the SEC's public EDGAR system (no key).

Context only, never part of a score. config/equity.yaml says which funds. A filed document never changes, so each one is
downloaded once and kept. Of a fund's own returns only the start of the file is read: the list of holdings behind it can be
8 MB long. The SEC allows ten requests a second and publishes each fund's filings as a feed.
"""
from __future__ import annotations

import math
import os
import re
import xml.etree.ElementTree as ET
from datetime import date

from ..config import equity, places
from ..http import FetchError, Http
from .base import frame
from .cbc import month_end

NAME = "SEC fund filings"
FEED = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={series}&type=NPORT-P&dateb=&owner=include&count=100&output=atom"
FOLDER = "https://www.sec.gov/Archives/edgar/data/{cik}/{number}/"
RETURNS_END = b"</returnInfo>"
FEED_HOURS = 20    # filings arrive a few times a year, so once a day is enough
SHARES = ("EC", "EP")   # common and preferred shares, among them depositary receipts


def filings(feed: bytes) -> list[tuple[str, date]]:
    """Accession number and filing date, oldest first, so a correction replaces what it corrects."""
    found = [(e.findtext("{*}content/{*}accession-number"), date.fromisoformat(e.findtext("{*}content/{*}filing-date")))
             for e in ET.fromstring(feed).iterfind("{*}entry")]
    return sorted(found, key=lambda f: (f[1], f[0]))


def period(document: bytes) -> date:
    return date.fromisoformat(re.search(rb"<repPdDate>(\d{4}-\d\d-\d\d)</repPdDate>", document)[1].decode())


def monthly(document: bytes, share_class: str) -> dict[date, float]:
    """Total return in % for each of the three months up to the reporting date."""
    end = period(document)
    row = re.search(rb'<monthlyTotReturn [^>]*classId="' + share_class.encode() + rb'"[^>]*>', document)
    if row is None:
        raise ValueError("the share class is not in this filing")
    out = {}
    for n in (1, 2, 3):   # rtn3 is the last month
        value = re.search(rb'rtn%d="([^"]*)"' % n, row[0])[1].decode()
        month = end.year * 12 + end.month - 1 - (3 - n)
        if value != "N/A":
            out[month_end(month // 12, month % 12 + 1)] = float(value)
    return out


def positions(document: bytes) -> list[dict]:
    """Every share in the fund: name, country, ISIN, currency, number of shares, value in US$, % of the fund, local currency per US$."""
    out = []
    for h in ET.fromstring(document).iterfind(".//{*}invstOrSec"):
        if h.findtext("{*}assetCat") not in SHARES:
            continue
        isin, foreign = h.find("{*}identifiers/{*}isin"), h.find("{*}currencyConditional")
        out.append({"name": h.findtext("{*}name"), "country": h.findtext("{*}invCountry"), "isin": None if isin is None else isin.get("value"),
                    "currency": h.findtext("{*}curCd") if foreign is None else foreign.get("curCd"),
                    "shares": float(h.findtext("{*}balance")), "usd": float(h.findtext("{*}valUSD")), "share": float(h.findtext("{*}pctVal")),
                    "per_usd": None if foreign is None else float(foreign.get("exchangeRt"))})
    return out


def weights(held: list[dict], known: dict[str, str]) -> dict[str, float]:
    """Each country's part of the shares in a fund, in %.

    Vanguard files Chinese companies listed in Hong Kong as Hong Kong. That counts as China here, which is right only for a fund
    whose index holds no Hong Kong companies, such as FTSE's emerging index. It files receipts that trade in New York as the United
    States: they go to the country of the same company's other shares, or else to "other"."""
    total, out = sum(h["share"] for h in held), {}
    home = {h["name"]: h["country"] for h in held if h["country"] != "US"}
    for h in held:
        where = home.get(h["name"]) if h["country"] == "US" else h["country"]
        code = known.get({"HK": "CN"}.get(where, where), "other")
        out[code] = out.get(code, 0) + h["share"] / total * 100
    return out


def fetch(countries, http: Http):
    settings = equity()
    if contact := os.environ.get("SEC_CONTACT", "").strip():   # the SEC asks regular users of its data to say who they are
        http.client.headers["User-Agent"] += f" {contact}"
    http.min_interval = max(http.min_interval, 0.15)
    rows, errors, listed = [], [], {}

    def add(country, series, when, value, unit, title, fund, number, filed, freq="M"):
        rows.append({"country": country, "series": series, "obs_date": when, "value": value, "unit": unit, "freq": freq, "source": NAME,
                     "source_series": title, "published_at": filed, "is_projection": False,
                     "source_url": FOLDER.format(cik=fund["cik"], number=number.replace("-", "")) + f"{number}-index.htm"})

    def document(fund: dict, number: str, until: bytes | None = None) -> bytes:
        return http.get_bytes(FOLDER.format(cik=fund["cik"], number=number.replace("-", "")) + "primary_doc.xml", hours=math.inf, until=until)

    def attempt(ticker: str, what: str, work):
        """All or nothing for each fund, so that a gap cannot replace a complete history."""
        fund, kept = settings["funds"][ticker], len(rows)
        try:
            if ticker not in listed:
                listed[ticker] = filings(http.get_bytes(FEED.format(series=fund["series"]), hours=FEED_HOURS))
            if not listed[ticker]:
                raise FetchError("no filings listed")
            work(fund, listed[ticker])
        except (FetchError, ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as e:
            del rows[kept:]
            http.forget(FEED.format(series=fund["series"]))
            errors.append(f"{ticker} {what}: {e if isinstance(e, FetchError) else f'unexpected format ({type(e).__name__}: {e})'[:160]}")

    codes = {c.iso3 for c in countries}
    wanted = [(iso3, t) for iso3, t in settings["markets"].items() if iso3 in codes] + [(t, t) for t in settings["benchmarks"].values()]
    for code, ticker in wanted:
        def returns(fund, found, code=code, ticker=ticker):
            months = {}
            for number, filed in found:
                months |= {m: (v, number, filed) for m, v in monthly(document(fund, number, RETURNS_END), fund["class"]).items()}
            for m, (v, number, filed) in sorted(months.items()):
                add(code, "fund_return", m, v, "% total return, US$", f"{fund['name']} ({ticker}), Form N-PORT", fund, number, filed)
        attempt(ticker, "returns", returns)

    company = settings["company"]

    def prices(fund, found):
        for number, filed in found:
            body = document(fund, number)
            for h in positions(body):
                if h["isin"] == company["isin"]:
                    title = f"{company['name']} shares held by {fund['name']} ({company['fund']}), Form N-PORT"
                    price = h["usd"] / h["shares"]
                    add(company["country"], "company_usd", period(body), price, "US$ per share", title, fund, number, filed, "Q")
                    add(company["country"], "company_local", period(body), price * h["per_usd"], f"{company['currency']} per share",
                        title, fund, number, filed, "Q")

    def limited(fund, found):
        """The company's part of the fund that stands in for its market, where index rules can hold it down."""
        number, filed = found[-1]
        body = document(fund, number)
        held = positions(body)
        part = sum(h["share"] for h in held if h["isin"] == company["isin"]) / sum(h["share"] for h in held) * 100
        add(company["country"], "company_weight", period(body), part, "% of the fund's shares",
            f"{company['name']} in {fund['name']}, Form N-PORT (calculated)", fund, number, filed, "Q")
    if company["country"] in codes:
        attempt(company["fund"], f"{company['name']} price", prices)
        if company["country"] in settings["markets"]:
            attempt(settings["markets"][company["country"]], f"{company['name']} weight", limited)

    broad = settings["benchmarks"]["ftse"]   # CalPERS' own benchmark is a FTSE index too
    known = {code: p.iso3 for code, p in places().items()}

    def breakdown(fund, found):
        number, filed = found[-1]
        body = document(fund, number)
        for iso3, share in weights(positions(body), known).items():
            add(iso3, "fund_weight", period(body), share, "% of the fund's shares",
                f"{fund['name']} ({broad}), shares held, Form N-PORT (calculated)", fund, number, filed, "Q")
    attempt(broad, "holdings", breakdown)
    return frame(rows), errors
