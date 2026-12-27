"""Global conditions from the FRED API, fetched live. Needs a free key in FRED_API_KEY.

FRED's terms forbid storing or caching its data, or putting it in a database, and restrict its use with AI.
So this is not in PROVIDERS: nothing here is written to disk, scored, or passed to the AI assistant.
Terms: https://fred.stlouisfed.org/docs/api/terms_of_use.html and https://fred.stlouisfed.org/legal/
"""
from __future__ import annotations

import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

import pandas as pd

from ..http import FetchError, Http

BASE = "https://api.stlouisfed.org/fred/series/observations"
START = "2006-01-01"
CLIENT = {"cache_dir": None, "min_interval": 0, "retries": 1, "timeout": 10}   # someone is waiting for the page

# id -> (name, unit, how a change is measured, original publisher)
SERIES = {
    "DFF": ("Federal funds rate", "%", "points", "Federal Reserve Board"),
    "DGS10": ("US 10-year Treasury yield", "%", "points", "Federal Reserve Board"),
    "DFII10": ("US 10-year real yield", "%", "points", "Federal Reserve Board"),
    "DCOILBRENTEU": ("Brent oil price", "USD per barrel", "percent", "US Energy Information Administration"),
}

# The key travels in the address, and httpx logs addresses at INFO level.
logging.getLogger("httpx").setLevel(logging.WARNING)


def key() -> str | None:
    return (os.environ.get("FRED_API_KEY") or "").strip() or None


def parse(text: str) -> pd.Series:
    """Values by date. FRED writes a missing value as "."."""
    try:
        rows = [(o["date"], o["value"]) for o in json.loads(text)["observations"]]
        s = pd.Series([v for _, v in rows], index=pd.to_datetime([d for d, _ in rows]), dtype=object)
    except (ValueError, KeyError, TypeError):
        raise FetchError("FRED: unexpected response format") from None
    s = pd.to_numeric(s, errors="coerce").astype(float).dropna().sort_index()
    if s.empty:
        raise FetchError("FRED: no values returned")
    return s


def fetch_indexes(http: Http, api_key: str, names: dict[str, str], start: str) -> tuple[dict[str, pd.Series], list[str]]:
    """Share indexes by their FRED id. They are Nasdaq's copyright: for personal use, and only while the page is open."""
    def one(series: str):
        try:
            return parse(http.live(f"{BASE}?" + urlencode(
                {"series_id": series, "observation_start": start, "file_type": "json", "api_key": api_key}))), None
        except FetchError as e:
            return None, e
    with ThreadPoolExecutor(4) as pool:   # someone is waiting for the page
        answers = dict(zip(names, pool.map(one, names)))
    out = {k: s for k, (s, _) in answers.items() if s is not None}
    failed = {k: e for k, (_, e) in answers.items() if e is not None}
    if not out and any(e.status == 400 for e in failed.values()):
        return {}, ["FRED did not accept the key. Check FRED_API_KEY in .env, then restart the app."]
    return out, [f"{names[k]}: {e}" for k, e in failed.items()]


def fetch(http: Http, api_key: str) -> tuple[dict[str, pd.Series], list[str]]:
    out, errors = {}, []
    for series in SERIES:
        try:
            out[series] = parse(http.live(f"{BASE}?" + urlencode(
                {"series_id": series, "observation_start": START, "file_type": "json", "api_key": api_key})))
        except FetchError as e:
            if e.status == 400:   # every series exists, so the key is what FRED objects to
                return {}, ["FRED did not accept the key. Check FRED_API_KEY in .env, then restart the app."]
            errors.append(f"{SERIES[series][0]}: {e}")
            if e.status is None and not out:
                break             # cannot reach FRED at all, so do not wait for every series
    return out, errors
