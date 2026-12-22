"""Download data and update the database:  python -m app.refresh  (from backend/)"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from . import store
from .config import countries, data_dir
from .http import Http
from .providers import PROVIDERS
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

    with ThreadPoolExecutor(len(PROVIDERS)) as pool:
        results = list(pool.map(one, PROVIDERS))
    store.save(results)
    return results


def main() -> int:
    results = run(force="--force" in sys.argv)
    for name, df, errors in results:
        print(f"{name}: {len(df):,} observations" + (f", {len(errors)} problem(s)" if errors else ""))
        for e in errors:
            print(f"  - {e}")
    return 0 if any(len(df) for _, df, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
