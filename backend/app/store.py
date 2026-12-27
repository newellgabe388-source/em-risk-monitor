"""DuckDB storage. A refresh edits a copy of the database, then swaps it in."""
from __future__ import annotations

import os
import shutil
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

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
CREATE TABLE IF NOT EXISTS news (
    country VARCHAR, title VARCHAR, url VARCHAR, domain VARCHAR, seen_at TIMESTAMP, retrieved_at TIMESTAMP,
    PRIMARY KEY (country, url)
);
CREATE TABLE IF NOT EXISTS refresh_log (
    run_at TIMESTAMP, source VARCHAR, status VARCHAR, rows INTEGER, errors VARCHAR
);
"""


# The Taiwan Stock Exchange shows the current month or the last day only. Earlier values of these series stay, so a history builds up.
GROWING = ("taiex", "taiex_return", "chip_share", "tsmc_share", "tsmc_close")


class DataFileError(Exception):
    """The data file cannot be used. The message says what to do."""


_saving = threading.Lock()


@contextmanager
def explained(path: Path):
    """Turn a file problem into advice. Only a damaged file may be called damaged: the advice there is to delete it."""
    try:
        yield
    except duckdb.Error as e:
        text = str(e)
        if any(sign in text for sign in ("not a valid DuckDB", "Corrupt database", "Could not read enough bytes")):
            raise DataFileError(f"The data file is damaged. Delete {path.name} from the data folder, "
                                "then run the refresh command.") from e
        if isinstance(e, duckdb.IOException):
            raise DataFileError(f"The data file {path.name} could not be used. Close any other program that has it open, "
                                "check for free disk space, then try again.") from e
        raise


def db_path() -> Path:
    return data_dir() / "monitor.duckdb"


def save(results: list[tuple[str, pd.DataFrame, list[str]]], path: Path | None = None,
         news: tuple[str, pd.DataFrame, list[str]] | None = None, keep_days: int = 90) -> None:
    """Write provider results. A country's series is replaced only if the provider returned it,
    so whatever failed keeps its last good values. Headlines are added to those already stored."""
    path = path or db_path()
    tmp = path.with_name(f"{path.stem}-{uuid4().hex}.tmp")   # its own name, so two refreshes cannot collide
    try:
        with _saving, explained(path):
            while True:
                before = _version(path)
                _write(results, path, tmp, news, keep_days)
                if _version(path) == before:
                    break
                tmp.unlink()   # another program saved in the meantime. Start again from its file, so nothing it added is lost
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _version(path: Path) -> tuple | None:
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_mtime_ns, stat.st_size


def _write(results, path: Path, tmp: Path, news, keep_days: int) -> None:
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
                        "(SELECT DISTINCT country, series FROM new) AND series NOT IN (SELECT unnest(?))", [list(GROWING)])
            con.execute("INSERT OR REPLACE INTO observations BY NAME SELECT * FROM new")
            con.unregister("new")
        if news:
            source, df, errors = news
            # No matching headline is a normal answer, so only errors make this a failure.
            status = "ok" if not errors else "partial" if len(df) else "failed"
            con.execute("INSERT INTO refresh_log VALUES (?, ?, ?, ?, ?)",
                        [now, source, status, len(df), "; ".join(errors)])
            if len(df):
                con.register("fresh", df.assign(retrieved_at=now).drop_duplicates(["country", "url"]))
                con.execute("INSERT OR REPLACE INTO news BY NAME SELECT * FROM fresh")
                con.unregister("fresh")
            con.execute("DELETE FROM news WHERE seen_at < ?", [now - timedelta(days=keep_days)])


def load(path: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    path = path or db_path()
    with explained(path), duckdb.connect(str(path), read_only=True) as con:
        obs = con.execute("SELECT * FROM observations ORDER BY country, series, obs_date").df()
        log = con.execute("SELECT * FROM refresh_log ORDER BY run_at DESC").df()
    obs["obs_date"] = pd.to_datetime(obs["obs_date"])
    return obs, log


def last_run(source: str, path: Path | None = None) -> tuple | None:
    """Time and status of a source's latest entry in the log."""
    path = path or db_path()
    with explained(path), duckdb.connect(str(path), read_only=True) as con:
        return con.execute("SELECT run_at, status FROM refresh_log WHERE source = ? ORDER BY run_at DESC LIMIT 1",
                           [source]).fetchone()


def last_download(ignore: str, path: Path | None = None) -> datetime | None:
    """When any source but one was last asked for, in UTC."""
    path = path or db_path()
    if not path.exists():
        return None
    with explained(path), duckdb.connect(str(path), read_only=True) as con:
        at = con.execute("SELECT max(run_at) FROM refresh_log WHERE source <> ?", [ignore]).fetchone()[0]
    return at and at.replace(tzinfo=timezone.utc)


def load_news(path: Path | None = None) -> pd.DataFrame:
    path = path or db_path()
    with explained(path), duckdb.connect(str(path), read_only=True) as con:
        if not con.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'news'").fetchone():
            return pd.DataFrame(columns=["country", "title", "url", "domain", "seen_at", "retrieved_at"])
        return con.execute("SELECT * FROM news ORDER BY seen_at DESC, title").df()
