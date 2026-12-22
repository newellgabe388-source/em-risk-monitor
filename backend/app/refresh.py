"""Download data and update the database:  python -m app.refresh  (from backend/)"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import store
from .config import countries, data_dir, news
from .http import Http
from .providers import NEWS, PROVIDERS
from .providers.base import frame


def run(force: bool = False) -> list[tuple]:
    def one(provider):
        # A client each, so providers run side by side while each site still sees spaced requests.
        http = Http(data_dir() / "cache", ttl_hours=0 if force else 12)
        try:
            df, errors = provider.fetch(countries(), http)
        except Exception as e:  # one broken provider must not stop the others
            df, errors = frame([]), [f"{type(e).__name__}: {e}"]
        return provider.NAME, df, errors

    def headlines():
        http = Http(data_dir() / "cache", ttl_hours=0 if force else 12, **NEWS.CLIENT)
        try:
            return NEWS.NAME, *NEWS.fetch(countries(), http, news())
        except Exception as e:
            return NEWS.NAME, pd.DataFrame(columns=NEWS.COLUMNS), [f"{type(e).__name__}: {e}"]

    with ThreadPoolExecutor(len(PROVIDERS) + 1) as pool:
        extra = pool.submit(headlines)
        results = list(pool.map(one, PROVIDERS))
        store.save(results)          # the news service can be slow, so the scores do not wait for it
        extra = extra.result()
    store.save([], news=extra, keep_days=news()["keep_days"])
    return [*results, extra]


def main() -> int:
    try:
        results = run(force="--force" in sys.argv)
    except store.DataFileError as e:
        print(e)
        return 1
    for name, df, errors in results:
        print(f"{name}: {len(df):,} {'headlines' if name == NEWS.NAME else 'observations'}" + (f", {len(errors)} problem(s)" if errors else ""))
        for e in errors:
            print(f"  - {e}")
    return 0 if any(len(df) for name, df, _ in results if name != NEWS.NAME) else 1


if __name__ == "__main__":
    sys.exit(main())
