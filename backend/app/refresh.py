"""Download data and update the database:  python -m app.refresh  (from backend/)"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from . import headlines, store
from .config import countries, data_dir, problem
from .http import Http
from .providers import CONTEXT, NEWS, PROVIDERS, SCORING
from .providers.base import frame


def run(force: bool = False, with_headlines: bool = True) -> list[tuple]:
    def one(provider):
        # A client each, so providers run side by side while each site still sees spaced requests.
        http = Http(data_dir() / "cache", ttl_hours=0 if force else 12)
        try:
            df, errors = provider.fetch(countries(), http)
        except Exception as e:  # one broken provider must not stop the others
            df, errors = frame([]), [f"{type(e).__name__}: {e}"]
        return provider.NAME, df, errors

    codes = {c.iso3 for c in countries()}
    active = [p for p in PROVIDERS if getattr(p, "ONLY", None) in {None, *codes}]
    first = not store.db_path().exists()
    with ThreadPoolExecutor(len(active)) as pool:
        jobs = {p.NAME: pool.submit(one, p) for p in active}
        if first:   # the fund filings take minutes the first time, and the scores do not need them
            store.save([jobs[p.NAME].result() for p in active if p in SCORING])
        results = [job.result() for job in jobs.values()]
    store.save([r for r in results if not first or r[0] in CONTEXT])
    if with_headlines:   # last, because the first time takes a few minutes and the scores should not wait
        try:
            results.append(headlines.collect())
        except Exception as e:
            results.append((NEWS.NAME, frame([]), [f"{type(e).__name__}: {e}"]))
    return results


def has_scored_data(results: list[tuple]) -> bool:
    names = {p.NAME for p in SCORING}
    return any(len(df) for name, df, _ in results if name in names)


def main() -> int:
    if wrong := problem():
        print(wrong)
        return 1
    try:
        results = run(force="--force" in sys.argv)
    except store.DataFileError as e:
        print(e)
        return 1
    for name, df, errors in results:
        print(f"{name}: {len(df):,} {'headlines' if name == NEWS.NAME else 'observations'}" + (f", {len(errors)} problem(s)" if errors else ""))
        for e in errors:
            print(f"  - {e}")
    return 0 if has_scored_data(results) else 1


if __name__ == "__main__":
    sys.exit(main())
