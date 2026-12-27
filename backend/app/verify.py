"""Check the dashboard against its sources:  python -m app.verify  (from backend/)

Downloads today's values again, recomputes every indicator, every score and the share market measures, and compares them
with what the app shows. It deliberately repeats the maths in plain Python, one country at a time, and does not use derive.py,
scoring.py, equity.py or the providers. Shared code would hide shared mistakes. It writes nothing.
"""
from __future__ import annotations

import csv
import io
import math
import re
import statistics
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import httpx
import pandas as pd
import yaml

from . import service, store
from .config import ROOT

# Indicator -> code, typed out again here on purpose.
WORLD_BANK = {
    "unemployment": "SL.UEM.TOTL.ZS", "interest_burden": "GC.XPN.INTP.RV.ZS", "reserves_months": "FI.RES.TOTL.MO",
    "external_debt": "DT.DOD.DECT.GN.ZS", "short_term_debt": "DT.DOD.DSTC.IR.ZS", "political_stability": "GOV_WGI_PV.EST",
    "rule_of_law": "GOV_WGI_RL.EST", "gov_effectiveness": "GOV_WGI_GE.EST"}
IMF = {"gdp_growth": "NGDP_RPCH", "gov_debt": "GGXWDG_NGDP", "fiscal_balance": "GGXCNL_NGDP", "current_account": "BCA_NGDPD"}
BIS = {"fx": ("WS_XRU", "D.{iso2}.{currency}.A", 550), "cpi": ("WS_LONG_CPI", "M.{iso2}.771", 900),
       "policy": ("WS_CBPOL", "M.{iso2}", 900)}
MISSING = {("TWN", "cpi"), ("TWN", "policy")}   # not at the BIS: see taiwan()
BANK = "https://www.cbc.gov.tw/"                # Taiwan's central bank
AGENT = {"User-Agent": "em-risk-monitor/0.1 (educational research tool)"}
BROKEN = (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError, StopIteration, ZeroDivisionError,
          zipfile.BadZipFile, csv.Error)        # a download that failed or that no longer has the known form


# ---- the maths, again ------------------------------------------------------------------------

def curve(value: float, points: list) -> float:
    if value <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if value <= x1:
            return y0 + (y1 - y0) * (value - x0) / (x1 - x0)
    return points[-1][1]


def indicators(raw: dict[str, dict[date, float]], today: date) -> dict[str, tuple[date, float]]:
    """Latest value of each indicator. `raw` maps a series name to its values by date."""
    raw = {k: {d: v for d, v in s.items() if d <= today} for k, s in raw.items()}
    out = {k: (max(s), s[max(s)]) for k, s in raw.items() if s and k not in ("fx", "cpi", "policy", "gpr")}
    days = sorted(raw.get("fx", {}))
    usd = [1 / raw["fx"][d] for d in days]
    if len(usd) > 90:
        moves = [math.log(b / a) for a, b in zip(usd[-91:], usd[-90:])]
        out["fx_vol"] = days[-1], statistics.stdev(moves) * math.sqrt(252) * 100
    if len(usd) >= 252:
        out["fx_drawdown"] = days[-1], (usd[-1] / max(usd[-252:]) - 1) * 100
    cpi, policy = raw.get("cpi", {}), raw.get("policy", {})
    if cpi:
        out["inflation"] = max(cpi), cpi[max(cpi)]
        real = {d: policy[d] - cpi[d] for d in cpi if d in policy}
        month = {(d.year, d.month): v for d, v in cpi.items()}
        change = {d: v - month[d.year - 1, d.month] for d, v in cpi.items() if (d.year - 1, d.month) in month}
        for name, s in (("real_policy_rate", real), ("inflation_momentum", change)):
            if s:
                out[name] = max(s), s[max(s)]
    months = sorted(raw.get("gpr", {}))
    if len(months) >= 123:
        share = [raw["gpr"][d] for d in months]
        out["geopolitical_risk"] = months[-1], (sum(share[-3:]) / 3) / (sum(share[-123:-3]) / 120)
    return out


def score(values: dict[str, tuple[date, float]], model: dict, today: date) -> float | None:
    """`model` is risk_model.yaml as written."""
    parts, covered = [], 0.0
    for category in model["categories"]:
        have = [(i["weight"], curve(values[i["id"]][1], i["points"])) for i in category["indicators"]
                if i.get("connected", True) and i["id"] in values
                and (today - values[i["id"]][0]).days <= i["max_age_days"]]
        weight = sum(w for w, _ in have)
        if have and weight >= model["rules"]["min_category_coverage"] - 1e-9:
            parts.append((category["weight"], sum(w * s for w, s in have) / weight))
            covered += category["weight"] * weight
    if covered < model["rules"]["min_total_coverage"] - 1e-9:
        return None
    return sum(w * s for w, s in parts) / sum(w for w, _ in parts)


def measures(own: list[float], broad: list[float], cash: list[float]) -> dict[str, float]:
    """The share market measures from monthly returns, oldest first. All are fractions."""
    level = top = 1.0
    worst = 0.0
    for r in own:
        level *= 1 + r
        top = max(top, level)
        worst = min(worst, level / top - 1)
    above = [r - c for r, c in zip(own, cash)]
    x, y = statistics.mean(broad), statistics.mean(own)
    slope = sum((b - x) * (a - y) for a, b in zip(own, broad)) / sum((b - x) ** 2 for b in broad)
    ordered, place = sorted(own), 0.05 * (len(own) - 1)
    low = int(place)
    cut = ordered[low] + (ordered[low + 1] - ordered[low]) * (place - low)
    return {"return": level ** (12 / len(own)) - 1, "volatility": statistics.stdev(own) * math.sqrt(12), "drawdown": worst,
            "sharpe": statistics.mean(above) / statistics.stdev(above) * math.sqrt(12), "beta": slope,
            "var": -cut, "cvar": -statistics.mean([r for r in own if r <= cut])}


def mix_volatility(weights: dict[str, float], returns: dict[str, list[float]]) -> float:
    """Square root of the sum of weight x weight x covariance over every pair of markets."""
    total = sum(weights.values())
    return math.sqrt(12 * sum(a * b / total ** 2 * statistics.covariance(returns[i], returns[j])
                              for i, a in weights.items() for j, b in weights.items()))


# ---- fresh downloads, by a different route where the source has one ---------------------------

def get(client: httpx.Client, url: str) -> httpx.Response:
    for attempt in range(4):
        try:
            r = client.get(url)
            r.raise_for_status()
            return r
        except httpx.HTTPError:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def month_end(year: int, month: int) -> date:
    return date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)


def flat_bis(body: bytes, name: str, countries, today: date) -> dict:
    """Independent fallback when the SDMX API is offline. The flat file has one row per observation."""
    wanted = {c.iso2: c for c in countries}
    result = {c.iso3: {} for c in countries}
    start = str(today - timedelta(days=BIS[name][2]))[:10 if name == "fx" else 7]
    with zipfile.ZipFile(io.BytesIO(body)) as archive, archive.open(archive.namelist()[0]) as file:
        reader = csv.reader(io.TextIOWrapper(file, encoding="utf-8-sig"))
        cols = {v.split(":")[0]: k for k, v in enumerate(next(reader))}
        for r in reader:
            period = r[cols["TIME_PERIOD"]]
            if period < start or r[cols["FREQ"]].split(":")[0] != ("D" if name == "fx" else "M"):
                continue
            c = wanted.get(r[cols["REF_AREA"]].split(":")[0])
            if c is None or r[cols["OBS_VALUE"]] in ("", "NaN"):
                continue
            if name == "fx" and (r[cols["CURRENCY"]].split(":")[0] != c.currency
                                 or r[cols["COLLECTION"]].split(":")[0] != "A"):
                continue
            if name == "cpi" and r[cols["UNIT_MEASURE"]].split(":")[0] != "771":
                continue
            when = date.fromisoformat(period) if name == "fx" else month_end(*map(int, period.split("-")))
            result[c.iso3][when] = float(r[cols["OBS_VALUE"]])
    if not any(result.values()):
        raise ValueError(f"No matching BIS {name} data")
    return result


def cells(body: bytes) -> dict[str, str]:
    """Cell name -> text on the first sheet of an .xlsx file."""
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        strings, sheet = (archive.read(f"xl/{n}.xml").decode() for n in ("sharedStrings", "worksheets/sheet1"))
    texts = [re.sub(r"<[^>]+>", "", s) for s in re.findall(r"<si>(.*?)</si>", strings, re.S)]
    return {name: texts[int(v)] if 't="s"' in kind else v for name, kind, v in re.findall(r'<c r="([A-Z]+\d+)"([^>/]*)><v>(.*?)</v>', sheet)}


def pages(client: httpx.Client, address: str) -> list[list[str]]:
    """Rows of a table on the English site of Taiwan's central bank."""
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", get(client, BANK + address).text, re.S)
    return [re.findall(r"<span>(?:<a[^>]*>)?([^<]+)", row) for row in rows[1:]]


def taiwan(client: httpx.Client) -> dict[str, dict[date, float]]:
    """What the World Bank and the BIS lack, by another way than the app's: the published inflation rate instead of the index, the
    list of rate changes instead of the monthly file, a web page instead of a data file, and quarters instead of years."""
    about = get(client, "https://data.gov.tw/api/v2/rest/dataset/6019").json()["result"]["distribution"]
    prices = get(client, next(d["resourceDownloadUrl"] for d in about if d["resourceFormat"] == "XML")).text
    cpi = {month_end(int(y), int(m)): float(v) for y, m, v in re.findall(
        r"<Item>總指數\([^<]*</Item><TIME_PERIOD>(\d{4})M(\d\d)</TIME_PERIOD><FREQ>M</FREQ><TYPE>年增率\(%\)</TYPE>\s*<Item_VALUE>([-\d.]+)<", prices)}
    steps = [(date(*map(int, r[0].split("/"))), float(r[1])) for r in pages(client, "en/lp-695-2.html")]   # newest first
    policy = {d: next(v for since, v in steps if since <= d) for d in cpi if d >= steps[-1][0]}

    # From here on in US$ million.
    reserves = {int(r[0][:4]): float(r[1]) * 1000 for r in pages(client, "en/lp-699-2-1-60.html") if r[0].endswith(".12")}
    quarters: dict[int, list] = {}
    for r in csv.DictReader(io.StringIO(get(client, BANK + "public/data/OpenData/經研處/BPQ2Q01.csv").content.decode("utf-8-sig"))):
        quarters.setdefault(int(r["期間"][:4]), []).append(r)
    total = lambda year, item: sum(float(r[f"經常帳-{item}"]) for r in quarters[year])
    debt, year, sheet = {}, 0, cells(get(client, BANK + "Public/Data/economic/statistics/bop/english/e_Debt2.xlsx").content)
    for n in range(10, 80):
        year = int(sheet[f"A{n}"]) if sheet.get(f"A{n}", "").strip().isdigit() else year
        if sheet.get(f"B{n}", "").strip().startswith("12 ("):
            debt[year] = float(sheet[f"C{n}"]), float(sheet[f"G{n}"])   # all of it, and the short-term part
    gdp, jobless = ({int(y): v for y, v in get(client, f"https://www.imf.org/external/datamapper/api/v1/{code}").json()["values"][code]["TWN"].items()}
                    for code in ("NGDPD", "LUR"))
    out: dict = {"cpi": cpi, "policy": policy, "reserves_months": {}, "external_debt": {}, "short_term_debt": {},
                 "unemployment": {date(y, 12, 31): v for y, v in jobless.items() if y < date.today().year}}
    for y in (y for y, rows in quarters.items() if len(rows) == 4 and y in reserves and y in debt):
        end, income = date(y, 12, 31), total(y, "初次所得：收入") - total(y, "初次所得：支出")
        out["reserves_months"][end] = reserves[y] / (sum(total(y, k) for k in ("商品：支出（進口）", "服務：支出（進口）", "初次所得：支出")) / 12)
        out["external_debt"][end] = debt[y][0] / (gdp[y] * 1000 + income) * 100
        out["short_term_debt"][end] = debt[y][1] / reserves[y] * 100
    return out


def download(countries, today: date) -> dict[str, dict[str, dict[date, float]]]:
    client = httpx.Client(timeout=60, follow_redirects=True, headers=AGENT)
    out: dict = {c.iso3: {} for c in countries}

    def world_bank(name):
        rows = get(client, f"https://api.worldbank.org/v2/country/{';'.join(out)}/indicator/{WORLD_BANK[name]}"
                           f"?format=json&per_page=1000&date={today.year - 8}:{today.year}").json()[1]
        for r in rows:
            if r["value"] is not None:   # the bank leaves Taiwan's code blank
                out[r["countryiso3code"] or "TWN"].setdefault(name, {})[date(int(r["date"]), 12, 31)] = r["value"]

    def imf(name):
        values = get(client, f"https://www.imf.org/external/datamapper/api/v1/{IMF[name]}").json()["values"][IMF[name]]
        for iso3 in out:
            out[iso3][name] = {date(int(y), 12, 31): v for y, v in values.get(iso3, {}).items() if int(y) < today.year}

    def bis(country, name):
        flow, key, days = BIS[name]
        start = str(today - timedelta(days=days))[:10 if name == "fx" else 7]
        text = get(client, f"https://stats.bis.org/api/v2/data/dataflow/BIS/{flow}/1.0/"
                           f"{key.format(iso2=country.iso2, currency=country.currency)}"
                           f"?c%5BTIME_PERIOD%5D=ge:{start}&format=csv").text
        series = {}
        for r in csv.DictReader(io.StringIO(text)):
            when = [int(x) for x in r["TIME_PERIOD"].split("-")]
            if r["OBS_VALUE"] not in ("", "NaN"):
                series[date(*when) if len(when) == 3 else month_end(*when)] = float(r["OBS_VALUE"])
        if not series:
            raise ValueError(f"Empty BIS response for {name}")
        out[country.iso3][name] = series

    def bis_flow(name):
        try:
            for c in countries:
                if (c.iso3, name) not in MISSING:
                    bis(c, name)
        except (httpx.HTTPError, KeyError, ValueError):
            print(f"BIS {name} API unavailable. Checking the separate flat CSV release.")
            data = get(client, f"https://data.bis.org/static/bulk/{BIS[name][0]}_csv_flat.zip")
            for iso3, series in flat_bis(data.content, name, countries, today).items():
                if (iso3, name) not in MISSING:
                    out[iso3][name] = series

    def gpr(_):
        table = pd.read_stata(io.BytesIO(get(client, "https://www.matteoiacoviello.com/gpr_files/data_gpr_export.dta").content))
        for iso3 in out:
            out[iso3]["gpr"] = {month_end(d.year, d.month): v for d, v in zip(table["month"], table[f"GPRC_{iso3}"])
                                if d.year >= 1985 and not math.isnan(v)}

    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(world_bank, k) for k in WORLD_BANK] + [pool.submit(imf, k) for k in IMF]
        jobs += [pool.submit(bis_flow, k) for k in BIS] + [pool.submit(gpr, None)]
        own = pool.submit(taiwan, client) if "TWN" in out else None
        for job in jobs:
            job.result()
        if own:
            out["TWN"] |= own.result()
    return out


def compare(detail: dict, values: dict, expected: float | None, model: dict, today: date) -> tuple[int, list[str]]:
    """(values checked, differences) for one country page."""
    limits = {i["id"]: i["max_age_days"] for c in model["categories"] for i in c["indicators"]}
    checked, problems = 0, []
    for item in (i for c in detail["categories"] for i in c["indicators"]):
        mine = values.get(item["id"])
        usable = mine is not None and (today - mine[0]).days <= limits[item["id"]]
        if not usable and item["score"] is None:
            continue
        checked += 1
        if not usable or item["score"] is None:
            problems.append(f"{item['name']}: app {item['value']} ({item['status']}), source {mine}")
        elif abs(mine[1] - item["value"]) > 0.0051 or str(mine[0]) != item["obs_date"]:
            problems.append(f"{item['name']}: app {item['value']} on {item['obs_date']}, source {mine[1]:.2f} on {mine[0]}")
    shown = detail["summary"]["score"]
    if (shown is None) != (expected is None) or (shown is not None and abs(shown - expected) > 0.051):
        problems.append(f"score: app {shown}, recomputed {expected}")
    return checked, problems


def compare_ecb(overview: dict, body: bytes, today: date, others: dict[str, dict[date, float]] | None = None) -> tuple[int, list[str]]:
    """Recompute USD returns from the full ECB CSV, separately from the dashboard's XML parser. `others` holds rates per dollar of
    currencies the ECB leaves out: on a day without one, the last rate of the five days before it counts."""
    with zipfile.ZipFile(io.BytesIO(body)) as archive, archive.open("eurofxref-hist.csv") as file:
        rows = {date.fromisoformat(r["Date"]): r for r in csv.DictReader(io.TextIOWrapper(file, encoding="utf-8-sig"))}
    days = sorted(d for d in rows if d <= today)
    if len(days) < 21 or (today - days[-1]).days > 5:
        raise ValueError("ECB history is missing or stale")
    end = days[-1]
    result = overview["monitor"]

    def dollars(code: str, day: date) -> float | None:
        if code in (others or {}):
            rate = next((others[code][d] for d in (day - timedelta(days=k) for k in range(6)) if d in others[code]), None)
            return rate and 1 / rate
        quote = rows[day].get(code)
        return None if quote in ("N/A", "", None) else float(rows[day]["USD"]) / float(quote)

    problems = [] if result["fx_end"] == str(end) else [f"ECB end date should be {end}"]
    checked = 0
    for n in (1, 5, 20):
        start = days[-n - 1]
        if result["fx_starts"][n] != str(start):
            problems.append(f"ECB {n}D start date should be {start}")
        for market in overview["countries"]:
            code = market["currency"]
            observed = market["fx_moves"][n]
            before, after = dollars(code, start), dollars(code, end)
            if before is None or after is None:
                if observed is not None:
                    problems.append(f"{code} {n}D has no matching pair of rates")
                continue
            expected = 100 * (after - before) / before
            checked += 1
            if observed is None or abs(expected - observed) > 0.00501:
                problems.append(f"{code} {n}D: app {observed}, source {expected:.2f}")
    if not checked:
        raise ValueError("No ECB returns could be checked")
    return checked, problems


def newest_returns(client: httpx.Client, fund: dict) -> dict[date, float]:
    """The three monthly returns in a fund's latest filing, in %."""
    feed = get(client, f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={fund['series']}&type=NPORT-P&count=10&output=atom").text
    number = max(re.findall(r"<accession-number>([\d-]+)</accession-number>", feed), key=lambda n: feed.split(n)[1].split("<filing-date>")[1][:10])
    text = get(client, f"https://www.sec.gov/Archives/edgar/data/{fund['cik']}/{number.replace('-', '')}/primary_doc.xml").text
    end = date.fromisoformat(re.search(r"<repPdDate>([\d-]+)<", text)[1])
    line = next(x for x in re.findall(r"<monthlyTotReturn [^>]+>", text) if f'"{fund["class"]}"' in x)
    months = [end, *(end := end.replace(day=1) - timedelta(days=1) for _ in range(2))]
    return {m: float(re.search(rf'rtn{3 - k}="([^"]+)"', line)[1]) for k, m in enumerate(months)}


def compare_shares(app, fresh: dict[str, dict[date, float]]) -> tuple[int, list[str]]:
    """Recompute the measures of the last five years from the stored monthly returns, after checking the newest of these against the
    funds' latest filings, and the volatility of CalPERS' disclosed shares from every pair of markets."""
    stored = lambda series: app.obs[app.obs["series"] == series]
    returns = {code: {d.date(): v for d, v in zip(g["obs_date"], g["value"])} for code, g in stored("fund_return").groupby("country")}
    cash = sorted((d.date(), v) for d, v in zip(stored("tbill_3m")["obs_date"], stored("tbill_3m")["value"]))
    checked, problems = 0, []
    for code, months in fresh.items():
        for month, value in months.items():
            checked += 1
            if abs(returns[code].get(month, math.inf) - value) > 1e-9:
                problems.append(f"{code} return for {month}: app {returns[code].get(month)}, filing {value}")
    page = app.equity()
    broad = page["benchmark"]["ticker"]
    codes = [m["iso3"] for m in page["markets"]]
    months = [d for d in sorted(returns[broad]) if str(d) <= page["end"]][-60:]
    series = {c: [returns[c][m] / 100 for m in months] for c in (*codes, broad)}
    at_start = [[v for d, v in cash if d <= m.replace(day=1) - timedelta(days=1)][-1] / 1200 for m in months]
    for name, shown in [(m["iso3"], m) for m in page["markets"]] + [(broad, page["benchmark"])]:
        for key, mine in measures(series[name], series[broad], at_start).items():
            value, digits = shown["risk"]["five"][key], 2 if key in ("sharpe", "beta") else 1
            mine = mine if digits == 2 else mine * 100
            checked += 1
            if abs(mine - value) > 0.5001 * 10 ** -digits:
                problems.append(f"{name} {key}: app {value}, recomputed {mine:.3f}")
    held = app.portfolio(app.mix("calpers"))
    weights = {c["iso3"]: c["weight"] for c in held["countries"] if c["iso3"] in series}
    mine, value = mix_volatility(weights, series) * 100, held["volatility"]["value"]
    print(f"Volatility of CalPERS' disclosed shares: app {value}%  recomputed {mine:.1f}%")
    return checked + 1, problems + ([] if abs(mine - value) < 0.0501 else [f"volatility of the disclosed shares: app {value}, recomputed {mine:.2f}"])


def main() -> int:
    try:
        app = service.current()
    except store.DataFileError as e:
        print(e)
        return 1
    if app is None:
        print("No data yet. Run the refresh command first.")
        return 1
    model = yaml.safe_load((ROOT / "config" / "risk_model.yaml").read_text(encoding="utf-8"))
    today = app.today.date()
    print("Downloading from the sources again...")
    try:
        fresh = download(app.countries, today)
    except BROKEN as e:
        print(f"Could not finish the download, so nothing was checked: {type(e).__name__}: {e}")
        return 1
    total = wrong = 0
    for c in app.countries:
        detail, values = app.country(c.iso3), indicators(fresh[c.iso3], today)
        expected = score(values, model, today)
        checked, problems = compare(detail, values, expected, model, today)
        total, wrong = total + checked, wrong + len(problems)
        print(f"{c.name:13} app {detail['summary']['score']}  recomputed {None if expected is None else round(expected, 1)}"
              f"  {checked} values  {'OK' if not problems else ''}")
        for p in problems:
            print(f"    {p}")
    print(f"{total} values checked, {wrong} differences.")
    try:
        with httpx.Client(timeout=45, follow_redirects=True, headers=AGENT) as client:
            archive = get(client, "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip")
            closing = {date(*map(int, r[0].split("/"))): float(r[1]) for r in pages(client, "en/lp-700-2-1-60.html")}
            checked, problems = compare_ecb(app.overview(), archive.content, today, {"TWD": closing})
            print(f"{checked} currency moves checked, {len(problems)} differences.")
            settings = yaml.safe_load((ROOT / "config" / "equity.yaml").read_text(encoding="utf-8"))
            funds = settings["markets"] | {t: t for t in settings["benchmarks"].values()}
            more, others = compare_shares(app, {code: newest_returns(client, settings["funds"][t]) for code, t in funds.items()})
    except BROKEN as e:
        print(f"Verification incomplete: {type(e).__name__}: {e}")
        return 1
    print(f"{more} share market values checked, {len(others)} differences.")
    for problem in problems + others:
        print(f"    {problem}")
    wrong += len(problems) + len(others)
    if wrong:
        print("A source may have published new numbers since your last refresh. Refresh, then run this again.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
