"""Check the dashboard against its sources:  python -m app.verify  (from backend/)

Downloads today's values again, recomputes every indicator and score, and compares them with what the app shows.
It deliberately repeats the maths in plain Python, one country at a time, and does not use derive.py, scoring.py
or the providers. Shared code would hide shared mistakes. It writes nothing.
"""
from __future__ import annotations

import csv
import io
import math
import statistics
import sys
import time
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


def download(countries, today: date) -> dict[str, dict[str, dict[date, float]]]:
    client = httpx.Client(timeout=60, follow_redirects=True,
                          headers={"User-Agent": "em-risk-monitor/0.1 (educational research tool)"})
    out: dict = {c.iso3: {} for c in countries}

    def world_bank(name):
        rows = get(client, f"https://api.worldbank.org/v2/country/{';'.join(out)}/indicator/{WORLD_BANK[name]}"
                           f"?format=json&per_page=1000&date={today.year - 8}:{today.year}").json()[1]
        for r in rows:
            if r["value"] is not None:
                out[r["countryiso3code"]].setdefault(name, {})[date(int(r["date"]), 12, 31)] = r["value"]

    def imf(name):
        values = get(client, f"https://www.imf.org/external/datamapper/api/v1/{IMF[name]}").json()["values"][IMF[name]]
        for iso3 in out:
            out[iso3][name] = {date(int(y), 12, 31): v for y, v in values.get(iso3, {}).items() if int(y) < today.year}

    def bis(job):
        country, name = job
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
        out[country.iso3][name] = series

    def gpr(_):
        table = pd.read_stata(io.BytesIO(get(client, "https://www.matteoiacoviello.com/gpr_files/data_gpr_export.dta").content))
        for iso3 in out:
            out[iso3]["gpr"] = {month_end(d.year, d.month): v for d, v in zip(table["month"], table[f"GPRC_{iso3}"])
                                if d.year >= 1985 and not math.isnan(v)}

    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(world_bank, k) for k in WORLD_BANK] + [pool.submit(imf, k) for k in IMF]
        jobs += [pool.submit(bis, (c, k)) for c in countries for k in BIS] + [pool.submit(gpr, None)]
        for job in jobs:
            job.result()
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


def main() -> int:
    try:
        app = service.current()
    except store.DataFileError as e:
        print(e)
        return 1
    if app is None:
        print("No data yet. Run the refresh command first.")
        return 1
    model = yaml.safe_load((ROOT / "config" / "risk_model.yaml").read_text())
    today = app.today.date()
    print("Downloading from the sources again...")
    try:
        fresh = download(app.countries, today)
    except (httpx.HTTPError, ValueError, KeyError) as e:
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
    if wrong:
        print("A source may have published new numbers since your last refresh. Refresh, then run this again.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
