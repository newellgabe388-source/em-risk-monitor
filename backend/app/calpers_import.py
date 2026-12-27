"""Read CalPERS' published list of international shares and give each security a country and an industry:  make calpers

CalPERS prints a name, a number of shares and a value for each security, and nothing else. Index funds must report the country,
currency and price of every share they hold, so each line is matched with a company in their filings for the same day:

1. Read the list from the PDF by the position of the columns, and compare the sum with the total CalPERS prints.
2. Match by price and name. Value divided by shares gives a price, and two companies rarely share both that price and a name.
   What is left is matched by name alone, and then the whole name has to agree.
3. Take the country from the funds that hold the company and the industry from the funds' shareholder reports.
4. Compare the countries with CalPERS' own totals by currency, where its reports have them for the same day.
5. Write calpers/holdings-<date>.csv. An index fund's split by country, industry and company goes to calpers/benchmark-<date>.csv
   to compare with. The dashboard reads only these two files.

Every rule and every decision made by hand is in calpers/mapping.yaml. Nothing is guessed: a security without a clear match keeps
an empty country, and the dashboard shows how much of the list that is.
"""
from __future__ import annotations

import csv
import html
import io
import math
import re
import sys
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass

import yaml

from .config import DEVELOPED, ROOT, data_dir, places
from .http import Http
from .providers import sec

FOLDER = ROOT / "calpers"
COLUMNS = ["list", "page", "name", "shares", "value", "country", "sector", "industry", "company", "match"]
SMALLEST = 0.1           # % of the index fund: smaller companies are left out of the file to compare with
CUT = 26                 # the list cuts names at about 28 characters, so the end of a longer name may be missing
PRICE_TOLERANCE = 3e-4   # of the price. Values are printed in whole dollars, so small holdings need more
LOOSE = 0.5              # with the same price, half the words of the name have to agree
RECEIPT = re.compile(r"\b(ADR|ADS|GDR|SPON)\b")   # trades in US dollars, wherever the company is from

# Words that say what kind of company or paper it is, not which one.
LEGAL = frozenset("THE CO LTD LT LIMITED INC CORP CORPORATION COMPANY COMPANIES COS PLC SA AG NV SE AB ASA AS OYJ SPA BHD BERHAD TBK PT PCL PJSC "
                  "QPSC PSC SAB CV DE AND OF GROUP GRP HOLDINGS HOLDING HLDGS HLDG PUBLIC PUB JOINT STOCK KGAA AKTIEBOLAG LP".split())
PAPER = frozenset("ADR ADS GDR SP SPS SPON SPN SPONS SPONSORED UNSPONSORED REG REGS REPR REP DEPOSITARY RECEIPT RECEIPTS CLASS CL CLS ORD "
                  "ORDINARY SHARE SHARES SHS SHRS FOREIGN FOREIG FOREI FORE FORGN FOR NVDR PREF PREFERENCE PRFD PFD PRF UNIT UNITS UTS CDI CPO "
                  "SER SERIES COMMON BR TEND GENUSSCHEIN PARTLY PAID".split())
FULL = {"INTL": "INTERNATIONAL", "IND": "INDUSTRIES", "INDS": "INDUSTRIES", "MFG": "MANUFACTURING", "TECH": "TECHNOLOGY",
        "PHARMA": "PHARMACEUTICAL", "FINL": "FINANCIAL", "PVT": "PRIVATE", "COMPANHIA": "CIA", "COMPAGNIE": "CIE", "SAINT": "ST",
        "NATL": "NATIONAL", "SVCS": "SERVICES", "MNG": "MINING"}


# ---- 1. the list -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Security:
    part: str       # which list of the report: shares or real estate funds
    page: int
    name: str
    shares: int
    value: int      # US$

    @property
    def price(self) -> float | None:
        return self.value / self.shares if self.shares > 0 and self.value > 0 else None


def read_page(printed: list[dict], part: str, page: int) -> tuple[list[Security], int | None]:
    """The lines of one page, and the total if it is on this page.

    `printed` holds each piece of text with its position. A number belongs to the first column whose right edge it does not pass:
    reading plain text instead would split "1 234" where the report prints the first digit a little apart from the rest."""
    lines = defaultdict(list)
    for w in printed:
        lines[round(w["bottom"] / 2)].append(w)
    head = next(line for line in lines.values() if {"Shares", "Book", "Market"} <= {w["text"] for w in line})
    edges = [next(w["x1"] for w in head if w["text"] == "Shares"), *(w["x1"] for w in head if w["text"] == "Value")]
    out, total = [], None
    for k in sorted(lines):
        line = sorted(lines[k], key=lambda w: w["x0"])
        if line[0]["bottom"] <= head[0]["bottom"] + 1 or (len(line) == 1 and re.fullmatch(r"\d{1,3}", line[0]["text"])):
            continue   # above the table, or the page number
        cells, name = ["", "", ""], []
        for w in line:
            if re.fullmatch(r"[\d,().-]+", w["text"]) and w["x0"] > 200 and w["x1"] > edges[0] - 75:
                cells[next((i for i, edge in enumerate(edges[:2]) if w["x1"] <= edge + 3), 2)] += w["text"]
            else:
                name.append(w["text"])
        shares, _, value = (int(re.sub(r"[(),]", "", c)) * (-1 if "(" in c else 1) if c else None for c in cells)
        if name == ["TOTAL"]:
            total = value
        elif shares is None or value is None:
            raise ValueError(f"page {page}: cannot read the line '{' '.join(w['text'] for w in line)}'")
        else:
            out.append(Security(part, page, " ".join(name), shares, value))
    return out, total


def read_list(pdf: bytes, parts: list[dict]) -> list[Security]:
    import pdfplumber   # only this step needs it, so the dashboard runs without it
    out = []
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        for part in parts:
            own, printed_total = [], None
            for page in range(part["pages"][0], part["pages"][1] + 1):
                rows, total = read_page(document.pages[page - 1].extract_words(x_tolerance=1.5, y_tolerance=2), part["id"], page)
                own += rows
                printed_total = total or printed_total
            check_total(own, printed_total, part)
            out += own
    return out


def check_total(rows: list[Security], printed: int | None, part: dict) -> None:
    """The sum may differ from the printed total only by rounding: half a dollar for each line at most."""
    found = sum(r.value for r in rows)
    if printed != part["total"] or abs(found - printed) > len(rows) / 2:
        raise ValueError(f"{part['name']}: the lines add up to {found:,}, the report prints {printed}, mapping.yaml expects {part['total']:,}")


# ---- 2. names and matching ---------------------------------------------------------------------

def split(name: str) -> list[str]:
    """Upper-case words without accents and marks. B+M and B&M are both BM, S F HOLDING is SF HOLDING, and L OREAL is LOREAL."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().upper().split("/")[0]
    s = re.sub(r"\b(\w{1,2}) ?[&+] ?(\w{1,2})\b", r"\1\2", re.sub(r"[.'’]", "", s))
    s = re.sub(r"^((?:[A-Z] )+)(?=\w)", lambda m: m[1].replace(" ", "") + " " * (len(m[1]) > 2), re.sub(r"[^A-Z0-9]+", " ", s).strip())
    return [FULL.get(w, w) for w in s.split()]


def words(name: str) -> tuple[str, ...]:
    """The words that tell companies apart: "Taiwan Cement Corp" is TAIWAN, CEMENT."""
    every = split(name)
    own = [w for i, w in enumerate(every) if len(w) > 1 and w not in PAPER and (w not in LEGAL or (w == "PUBLIC" and i == 0))]
    return tuple(own or [w for w in every if w not in PAPER] or every)


def listed_words(name: str) -> tuple[str, ...]:
    """The same for a name in the CalPERS list. It writes J Sainsbury as SAINSBURY (J), and a single last letter is the share class."""
    plain = re.sub(r" [A-H]$", "", re.sub(r"^(\w+) \((\w)\)", r"\2 \1", name))
    last, own = split(plain)[-1], words(plain)
    if len(name) >= CUT and len(own) > 1 and own[-1] == last and any(w.startswith(last) for w in LEGAL | PAPER):
        return own[:-1]   # HOLD at the end of a cut name is the start of HOLDINGS
    return own


def alike(a: str, b: str) -> bool:
    """Equal, or one is short for the other: ELEC is the start of ELECTRONICS, and CHEMICAL and CHEMISTRY share four letters."""
    short = min(len(a), len(b))
    return a == b or (short >= 3 and (a.startswith(b) or b.startswith(a))) or (short >= 4 and a[:4] == b[:4])


def agreement(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    """Part of the words in `a` that `b` also has. Exactly half counts only if the first word is among them."""
    hits = [any(alike(w, x) for x in b) for w in a]
    share = sum(hits) / len(hits)
    return share if share > LOOSE or (share == LOOSE and hits[0]) else 0.0


def same_name(a: tuple[str, ...], b: tuple[str, ...], cut: bool) -> bool:
    """Every word agrees. If the end of `a` is missing, only as far as it goes."""
    if cut and len(b) > len(a):
        b = b[:len(a)]
    return len(a) == len(b) and all(p == q or (cut and i == len(a) - 1 and (q.startswith(p) or p.startswith(q)))
                                    for i, (p, q) in enumerate(zip(a, b)))


@dataclass(frozen=True)
class Filed:
    """One line of a fund's filing."""
    fund: str
    name: str
    isin: str | None
    country: str | None   # two-letter code: where the company is registered, or where the share trades
    currency: str | None
    price: float          # US$ per share
    value: float          # US$ held by the fund
    words: tuple[str, ...]


class Catalogue:
    """Everything the reference funds filed, searchable by price and by name."""

    def __init__(self, filed: list[Filed], same_day: set[str]):
        self.priced = sorted((f for f in filed if f.fund in same_day), key=lambda f: f.price)
        self.prices = [f.price for f in self.priced]
        self.named, self.companies, self.isins = defaultdict(list), defaultdict(list), defaultdict(list)
        for f in filed:
            self.named[f.words[0][:4]].append(f)
            self.companies[f.words].append(f)
            self.isins[f.isin].append(f)

    def find(self, s: Security, name: str | None = None) -> tuple[str, Filed] | None:
        """How the security was matched, and with what. `name` replaces the printed one."""
        own = words(name) if name else listed_words(s.name)
        if s.price:
            tolerance = max(PRICE_TOLERANCE, 1.5 / s.value)
            near = self.priced[bisect_left(self.prices, s.price * (1 - tolerance)):bisect_right(self.prices, s.price * (1 + tolerance))]
            best = max(near, key=lambda f: agreement(own, f.words), default=None)
            if best and agreement(own, best.words) > 0:
                return "price and name", best
        for cut in (False, True) if len(s.name) >= CUT and not name else (False,):
            found = [f for f in self.named[own[0][:4]] if same_name(own, f.words, cut)]
            if found:
                return ("name", found[0]) if len({f.words for f in found}) == 1 else None
        return None


# ---- 3. country --------------------------------------------------------------------------------

def country(records: list[Filed], funds: dict, currencies: dict[str, str], known: dict[str, str]) -> str | None:
    """Three-letter code from the filings of one share. See mapping.yaml for the order of the rules."""
    held_by = {r.fund for r in records}
    for fund in held_by:
        if own := funds[fund].get("country"):
            return own
    for r in records:
        if funds[r.fund].get("emerging") and r.currency in currencies:
            return currencies[r.currency]
    if any(funds[r.fund].get("emerging") for r in records):
        # An emerging market fund's shares in US dollars: receipts. "US" is only where they trade.
        codes = [r.country for r in records if r.country != "US"]
    else:
        codes = ["HK" if r.currency == "HKD" else r.country for r in records]
    found = Counter(known[c] for c in codes if c in known)
    if found:
        return found.most_common(1)[0][0]
    return None if any(funds[r.fund].get("emerging") for r in records) else DEVELOPED


def place(match: Filed, book: Catalogue, *rules) -> str | None:
    """The country of the matched share or, if its own filings do not say, of the same company's other shares."""
    own = country(book.isins[match.isin], *rules)
    if own:
        return own
    others = {country(book.isins[f.isin], *rules) for f in book.companies[match.words]} - {None}
    return others.pop() if len(others) == 1 else None


# ---- 4. industry -------------------------------------------------------------------------------

def table_rows(page: str):
    for row in re.split(r"<tr\b", page)[1:]:
        cells = re.split(r"<td\b[^>]*>", row.split("</tr", 1)[0])[1:]
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in cells]
        yield [c for c in cells if c]


def industries(page: str, layout: str, known: set[str]) -> dict[tuple[str, ...], Counter]:
    """Company -> how often each industry is printed for it.

    layout "column": name, industry, shares, value on each line.   "heading": the industry stands above its companies."""
    out, heading = defaultdict(Counter), None
    number = re.compile(r"\$? ?[\d,]+")
    for cells in table_rows(page):
        if layout == "column":
            if len(cells) == 5 and re.fullmatch(r"[a-z](,[a-z])*", cells[0]):
                cells = cells[1:]   # marks for footnotes
            if len(cells) == 4 and cells[1] in known and number.fullmatch(cells[2]) and number.fullmatch(cells[3]):
                out[company_words(cells[0])][cells[1]] += 1
        elif len(cells) <= 2 and cells and (m := re.fullmatch(r"(.+?)(?: — [\d.]+ ?%| \(continued\))", cells[0])):
            heading = m[1] if m[1] in known else None   # other funds group by country
        elif len(cells) == 3 and heading and number.fullmatch(cells[1]) and number.fullmatch(cells[2]):
            out[company_words(cells[0])][heading] += 1
    return out


def company_words(name: str) -> tuple[str, ...]:
    """A name in a shareholder report, without footnote marks and share class."""
    name = re.sub(r"\s*\([a-z](?:,\s?[a-z])*\)", "", name)
    return words(re.sub(r",? (Class [A-Z]\d?|Series [A-Z]\d?|Preference Shares|ADR|GDR|NVS|New|Foreign)\b.*$", "", name))


def usual(industry: dict[tuple[str, ...], Counter], company: tuple[str, ...]) -> str:
    """The industry printed most often for a company, or nothing."""
    return max(industry.get(company, {}).items(), key=lambda x: x[1], default=("",))[0]


# ---- all together ------------------------------------------------------------------------------

def assign(listed: list[Security], book: Catalogue, industry: dict[tuple[str, ...], Counter], rules: dict, known: dict[str, str]) -> list[dict]:
    sector = {i: group for group, members in rules["sectors"].items() for i in members}
    out = []
    for s in listed:
        hand = rules["by_hand"].get(s.name)
        found = book.find(s, rules["renamed"].get(s.name))
        where = hand["country"] or None if hand else place(found[1], book, rules["funds"], rules["currencies"], known) if found else None
        kind = usual(industry, found[1].words) if found else ""
        out.append({"list": s.part, "page": s.page, "name": s.name, "shares": s.shares, "value": s.value, "country": where or "",
                    "sector": sector.get(kind, ""), "industry": kind, "company": found[1].name if found else "",
                    "match": "by hand" if hand else found[0] if found and where else "",
                    "dollars": bool(RECEIPT.search(s.name) or (found and found[1].currency == "USD"))})
    return out


def by_currency(rows: list[dict], totals: dict[str, float], currencies: dict[str, str]) -> dict[str, float]:
    """How far the shares given to a country are from CalPERS' own total in its currency (US$ thousand), in %.
    What trades in US dollars is not in that total."""
    found = Counter()
    for r in rows:
        if not r["dollars"]:
            found[r["country"]] += r["value"]
    return {c: (found[currencies[c]] / (total * 1000) - 1) * 100 for c, total in totals.items()}


def fund_split(filed: list[Filed], listed: list[dict], book: Catalogue, industry: dict[tuple[str, ...], Counter], rules: dict,
               known: dict[str, str]) -> list[dict]:
    """The split of an index fund by country, industry and company, in % of its shares, by the same rules. `listed` are the finished
    lines of CalPERS' list: a company they share gets the same spelling in both files."""
    called = {words(r["company"]): r["company"] for r in sorted(listed, key=lambda r: r["value"]) if r["company"]}
    sector = {i: group for group, members in rules["sectors"].items() for i in members}
    total, by = sum(f.value for f in filed), {"country": Counter(), "sector": Counter(), "company": Counter()}
    for f in filed:
        share = f.value / total * 100
        by["country"][place(f, book, rules["funds"], rules["currencies"], known) or ""] += share
        by["sector"][sector.get(usual(industry, f.words), "")] += share
        by["company"][called.get(f.words, f.name)] += share
    return [{"by": kind, "name": name, "weight": round(share, 4)} for kind, split in by.items() for name, share in split.most_common()
            if kind != "company" or share >= SMALLEST]


def filed_shares(fund: str, document: bytes) -> list[Filed]:
    """Without the shares that a fund counts as worthless, such as Russian ones."""
    return [Filed(fund, h["name"], h["isin"] or f"{fund} {h['name']}", h["country"], h["currency"], h["usd"] / h["shares"], h["usd"], w)
            for h in sec.positions(document) if h["shares"] > 0 and h["usd"] > 0 and (w := words(h["name"]))]


def report(rows: list[dict]) -> str:
    total = sum(r["value"] for r in rows)
    by = Counter()
    for r in rows:
        by[r["match"] or "not matched"] += r["value"]
    lines = [f"{len(rows):,} securities, ${total / 1e9:,.3f} billion", *(f"  {how}: {v / total:.2%}" for how, v in by.most_common())]
    lost = sorted((r for r in rows if not r["country"]), key=lambda r: -r["value"])
    lines += [f"No country for {len(lost)} securities worth ${sum(r['value'] for r in lost) / 1e6:,.0f} million. The largest:"]
    return "\n".join(lines + [f"  {r['name']}: ${r['value'] / 1e6:,.1f} million" for r in lost[:15]])


def write(name: str, columns: list[str], rows: list[dict]) -> None:
    with (FOLDER / name).open("w", newline="", encoding="utf-8") as f:
        table = csv.DictWriter(f, columns, lineterminator="\n", extrasaction="ignore")
        table.writeheader()
        table.writerows(rows)
    print(f"Wrote calpers/{name}")


def run() -> None:
    rules = yaml.safe_load((FOLDER / "mapping.yaml").read_text(encoding="utf-8"))
    papers = yaml.safe_load((FOLDER / "disclosures.yaml").read_text(encoding="utf-8"))["documents"]
    known = {code: p.iso3 for code, p in places().items()}
    http = Http(cache_dir=data_dir() / "cache", timeout=300, min_interval=0.2)   # the SEC allows ten requests a second
    filed, days = [], {}
    for ticker, fund in rules["funds"].items():
        print(f"Reading the filing of {fund['name']}", flush=True)
        address = sec.FOLDER.format(cik=fund["cik"], number=fund["filing"].replace("-", "")) + "primary_doc.xml"
        document = http.get_bytes(address, hours=math.inf)
        days[ticker] = sec.period(document)
        filed += filed_shares(ticker, document)
    book = Catalogue(filed, {t for t, f in rules["funds"].items() if f.get("day") == "same"})
    names = {i for members in rules["sectors"].values() for i in members}
    industry = defaultdict(Counter)
    for r in rules["reports"]:
        print(f"Reading industries from {r['name']}", flush=True)
        for company, found in industries(http.get_bytes(r["url"], hours=math.inf).decode("utf-8", "replace"), r["layout"], names).items():
            industry[company].update(found)
    for entry in rules["lists"]:
        print(f"Reading CalPERS' list of {entry['as_of']}", flush=True)
        listed = read_list(http.get_bytes(papers[entry["document"]]["url"], hours=math.inf), entry["parts"])
        rows = assign(listed, book, industry, rules, known)
        if unused := (set(rules["by_hand"]) | set(rules["renamed"])) - {s.name for s in listed}:
            print(f"Warning: mapping.yaml names securities that are not in the list: {', '.join(sorted(unused))}")
        write(f"holdings-{entry['as_of']}.csv", COLUMNS, rows)
        ticker = entry["benchmark"]
        write(f"benchmark-{entry['as_of']}.csv", ["fund", "date", "by", "name", "weight"],
              [{"fund": ticker, "date": days[ticker], **row}
               for row in fund_split([f for f in filed if f.fund == ticker], rows, book, industry, rules, known)])
        print(report(rows))
        if own := entry.get("by_currency"):
            apart = sorted(by_currency(rows, own["equity"], rules["currencies"]).items(), key=lambda x: -abs(x[1]))
            print("Against CalPERS' own totals by currency: " + ", ".join(f"{c} {d:+.1f}%" for c, d in apart))


if __name__ == "__main__":
    try:
        run()
    except ImportError:
        sys.exit("Reading the PDF needs one more package. Run: make calpers")
