"""BIS statistics API (SDMX, no key): exchange rates, consumer prices and policy rates."""
from __future__ import annotations

import io

import pandas as pd

from ..http import FetchError, Http
from .base import COLUMNS, frame

NAME = "BIS"
BASE = "https://stats.bis.org/api/v1/data"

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


def fetch(countries, http: Http):
    frames, errors = [], []
    iso3 = {c.iso2: c.iso3 for c in countries} | {"US": "USA"}
    # One request per country: a single failure then costs one country, not all of them.
    jobs = [(series, flow, key.format(iso2=c.iso2, currency=c.currency), freq, unit, start, c.iso3)
            for series, (flow, key, freq, unit, start) in SERIES.items() for c in countries]
    for series, flow, path, freq, unit, start, name in [*jobs, (*DOLLAR, "USA")]:
        url = f"{BASE}/{flow}/{path}/all?startPeriod={start}&format=csv"
        try:
            frames.append(parse(http.get(url), series, flow, freq, unit, iso3))
        except FetchError as e:
            http.forget(url)
            errors.append(f"{flow} {name}: {e}")
        except (ValueError, KeyError) as e:
            http.forget(url)
            errors.append(f"{flow} {name}: unexpected response format ({type(e).__name__})")
    return (pd.concat(frames, ignore_index=True) if frames else frame([])), errors
