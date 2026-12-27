"""BIS statistics API (SDMX, no key): exchange rates, consumer prices and policy rates."""
from __future__ import annotations

import csv
import io
import zipfile

import pandas as pd

from ..http import FetchError, Http
from .base import COLUMNS, frame, supplied

NAME = "BIS"
BASE = "https://stats.bis.org/api/v1/data"
BULK = "https://data.bis.org/static/bulk"

# our series id -> (dataflow, key template, frequency, unit, first period)
SERIES = {
    "fx_usd": ("WS_XRU", "D.{iso2}.{currency}.A", "D", "local currency per USD", "2006-01-01"),
    "cpi_yoy": ("WS_LONG_CPI", "M.{iso2}.771", "M", "% y/y", "2005-01"),
    "policy_rate": ("WS_CBPOL", "M.{iso2}", "M", "% per year", "2005-01"),
}

# One worldwide series, used by the dollar scenario: the broad US dollar index, stored under "USA".
DOLLAR = ("usd_broad", "WS_EER", "M.N.B.US", "M", "index, monthly average", "2005-01")


def parse(text: str, series: str, flow: str, freq: str, unit: str, iso3: dict[str, str]) -> pd.DataFrame:
    raw = pd.read_csv(io.StringIO(text), dtype=str)
    if not {"REF_AREA", "TIME_PERIOD", "OBS_VALUE"} <= set(raw.columns):
        raise FetchError(f"{flow}: unexpected response format")
    dates = pd.to_datetime(raw["TIME_PERIOD"])
    if freq == "M":
        dates = dates + pd.offsets.MonthEnd(0)
    out = pd.DataFrame({
        "country": raw["REF_AREA"].map(iso3), "series": series, "obs_date": dates,
        "value": pd.to_numeric(raw["OBS_VALUE"], errors="coerce"), "unit": unit, "freq": freq,
        "source": NAME, "source_series": flow, "source_url": f"https://data.bis.org/topics/{TOPIC[flow]}",
        "published_at": None, "is_projection": False,
    })
    return frame(out.dropna(subset=["country"])[COLUMNS].to_dict("records"))


TOPIC = {"WS_XRU": "XRU", "WS_LONG_CPI": "CPI", "WS_CBPOL": "CBPOL", "WS_EER": "EER"}


def bulk(body: bytes, flow: str, keys: dict[str, str], freq: str, start: str) -> pd.DataFrame:
    """Read only the exact SDMX keys we use. A file can mix daily, monthly and quarterly columns."""
    rows = []
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        info = archive.getinfo(f"{flow}_csv_col.csv")
        if info.file_size > 150_000_000:
            raise FetchError(f"{flow}: unexpected file size")
        with archive.open(info) as raw:
            reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig"))
            header = next(reader)
            key_column = header.index("Series")
            periods = [(i, date) for i, date in enumerate(header)
                       if len(date) == len(start) and date >= start and date[4:5] == "-" and date[5:7].isdigit()]
            for record in reader:
                country = keys.get(record[key_column])
                if country:
                    rows.extend((country, d, record[i]) for i, d in periods if record[i])
    df = pd.DataFrame(rows, columns=["country", "obs_date", "value"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["obs_date"] = pd.to_datetime(df["obs_date"])
    if freq == "M":
        df["obs_date"] += pd.offsets.MonthEnd(0)
    return df.dropna()


def fetch(countries, http: Http):
    frames, errors = [], []
    iso3 = {c.iso2: c.iso3 for c in countries} | {"US": "USA"}
    # Four official archives cover all countries. Fall back to the API only for missing keys.
    api_down = False
    for series, (flow, key, freq, unit, start) in (SERIES | {DOLLAR[0]: DOLLAR[1:]}).items():
        if series == "usd_broad":
            keys = {key.replace(".", ":"): "USA"}
        else:
            keys = {key.format(iso2=c.iso2, currency=c.currency).replace(".", ":"): c.iso3 for c in supplied(countries, series, "bis")}
        url = f"{BULK}/{flow}_csv_col.zip"
        found = set()
        try:
            data = bulk(http.get_bytes(url), flow, keys, freq, start)
            if data.empty:
                raise FetchError(f"{flow}: no matching data")
            frames.append(data.assign(series=series, unit=unit, freq=freq, source=NAME, source_series=flow,
                                      source_url=f"https://data.bis.org/topics/{TOPIC[flow]}",
                                      published_at=None, is_projection=False)[COLUMNS])
            found = set(data["country"])
        except (FetchError, csv.Error, ValueError, IndexError, KeyError, StopIteration, zipfile.BadZipFile):
            http.forget(url)
        for code, name in keys.items():
            if name in found:
                continue
            if api_down:
                errors.append(f"{flow} {name}: missing from download and API unavailable")
                continue
            url = f"{BASE}/{flow}/{code.replace(':', '.')}/all?startPeriod={start}&format=csv"
            try:
                part = parse(http.get(url), series, flow, freq, unit, iso3)
                part = part[part["country"] == name]
                if part.empty:
                    raise FetchError("no matching data")
                frames.append(part)
            except (FetchError, ValueError, KeyError) as e:
                http.forget(url)
                api_down = isinstance(e, FetchError) and e.status in (429, 502, 503, 504)
                errors.append(f"{flow} {name}: {e if isinstance(e, FetchError) else 'unexpected response format'}")
    return (pd.concat(frames, ignore_index=True) if frames else frame([])), errors
