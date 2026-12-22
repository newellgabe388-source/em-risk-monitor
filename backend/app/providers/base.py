"""Shape shared by all providers. Every value carries its own provenance."""
from __future__ import annotations

import pandas as pd

COLUMNS = ["country", "series", "obs_date", "value", "unit", "freq", "source",
           "source_series", "source_url", "published_at", "is_projection"]


def frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["value"] = pd.to_numeric(df["value"], errors="coerce").astype(float)
    df["obs_date"] = pd.to_datetime(df["obs_date"])
    return df.dropna(subset=["value", "obs_date"]).reset_index(drop=True)
