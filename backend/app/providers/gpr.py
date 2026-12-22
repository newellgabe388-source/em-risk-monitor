"""Country-specific Geopolitical Risk Index (Caldara and Iacoviello), one monthly file, no key.

Each value is the share of articles in ten US, UK and Canadian newspapers that discuss geopolitical
tension and mention the country. We read the Stata file because pandas needs nothing extra for it.
"""
from __future__ import annotations

import io

import pandas as pd

from ..http import FetchError, Http
from .base import COLUMNS, frame

NAME = "Geopolitical Risk Index"
URL = "https://www.matteoiacoviello.com/gpr_files/data_gpr_export.dta"
PAGE = "https://www.matteoiacoviello.com/gpr_country.htm"


def parse(body: bytes, wanted: list[str]) -> tuple[pd.DataFrame, list[str]]:
    with pd.io.stata.StataReader(io.BytesIO(body)) as reader:
        raw = reader.read()
        stamp = pd.to_datetime(reader.time_stamp, format="%d %b %Y %H:%M", errors="coerce")
    raw = raw[raw["month"] >= "1985-01-01"]   # the ten-newspaper index starts here
    parts, errors = [], []
    for iso3 in wanted:
        code = f"GPRC_{iso3}"
        if code not in raw:
            errors.append(f"no series for {iso3}")
            continue
        parts.append(pd.DataFrame({
            "country": iso3, "series": "gpr_share", "obs_date": raw["month"] + pd.offsets.MonthEnd(0),
            "value": raw[code].astype(float), "unit": "% of newspaper articles", "freq": "M", "source": NAME,
            "source_series": code, "source_url": PAGE,
            "published_at": None if pd.isna(stamp) else stamp.date().isoformat(), "is_projection": False})[COLUMNS])
    return (frame(pd.concat(parts).to_dict("records")) if parts else frame([])), errors


def fetch(countries, http: Http):
    try:
        return parse(http.get_bytes(URL), [c.iso3 for c in countries])
    except FetchError as e:
        problem = str(e)
    except (ValueError, KeyError, TypeError) as e:
        problem = f"unexpected file format ({type(e).__name__})"
    http.forget(URL)
    return frame([]), [problem]
