"""DuckDB storage. A refresh edits a copy of the database, then swaps it in."""
from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from .config import data_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    country VARCHAR, series VARCHAR, obs_date DATE, value DOUBLE, unit VARCHAR, freq VARCHAR,
    source VARCHAR, source_series VARCHAR, source_url VARCHAR, published_at DATE,
    is_projection BOOLEAN, retrieved_at TIMESTAMP,
    PRIMARY KEY (country, series, obs_date)
);
CREATE TABLE IF NOT EXISTS refresh_log (
    run_at TIMESTAMP, source VARCHAR, status VARCHAR, rows INTEGER, errors VARCHAR
);
"""


def db_path() -> Path:
    return data_dir() / "monitor.duckdb"


def save(results: list[tuple[str, pd.DataFrame, list[str]]], path: Path | None = None) -> None:
    """Write provider results. A country's series is replaced only if the provider returned it,
    so whatever failed keeps its last good values."""
    path = path or db_path()
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    if path.exists():
        shutil.copy2(path, tmp)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with duckdb.connect(str(tmp)) as con:
        con.execute(SCHEMA)
        for source, df, errors in results:
            status = "ok" if len(df) and not errors else "partial" if len(df) else "failed"
            con.execute("INSERT INTO refresh_log VALUES (?, ?, ?, ?, ?)",
                        [now, source, status, len(df), "; ".join(errors)])
            if df.empty:
                continue
            new = df.assign(retrieved_at=now,
                            published_at=pd.to_datetime(df["published_at"])).drop_duplicates(
                ["country", "series", "obs_date"], keep="last")
            con.register("new", new)
            con.execute("DELETE FROM observations WHERE (country, series) IN "
                        "(SELECT DISTINCT country, series FROM new)")
            con.execute("INSERT INTO observations BY NAME SELECT * FROM new")
            con.unregister("new")
    os.replace(tmp, path)


def load(path: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    path = path or db_path()
    with duckdb.connect(str(path), read_only=True) as con:
        obs = con.execute("SELECT * FROM observations ORDER BY country, series, obs_date").df()
        log = con.execute("SELECT * FROM refresh_log ORDER BY run_at DESC").df()
    obs["obs_date"] = pd.to_datetime(obs["obs_date"])
    return obs, log
