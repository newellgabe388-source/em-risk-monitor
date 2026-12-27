"""Shape shared by all providers. Every value carries its own provenance."""
from __future__ import annotations

import csv
import io

import pandas as pd

COLUMNS = ["country", "series", "obs_date", "value", "unit", "freq", "source",
           "source_series", "source_url", "published_at", "is_projection"]


def frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["value"] = pd.to_numeric(df["value"], errors="coerce").astype(float)
    df["obs_date"] = pd.to_datetime(df["obs_date"])
    return df.dropna(subset=["value", "obs_date"]).reset_index(drop=True)


def supplied(countries, series: str, by: str) -> list:
    """The countries whose `series` this provider supplies. countries.yaml can name another provider, or `none`."""
    return [c for c in countries if c.sources.get(series, by) == by]


def named(countries, series: str, by: str) -> list:
    """The countries for which countries.yaml names this provider, in place of the usual one."""
    return [c for c in countries if c.sources.get(series) == by]


def table(body: bytes) -> list[dict[str, str]]:
    """Rows of a CSV file with a header line."""
    rows = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    return [r for r in rows if any(isinstance(v, str) and v.strip() for v in r.values())]
