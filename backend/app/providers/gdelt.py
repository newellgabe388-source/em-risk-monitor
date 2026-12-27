"""Headlines from GDELT (no key). Context only: headlines never affect a score.

GDELT has two routes and both are used. headlines.py decides when, and which articles are kept.
  lists   Every article GDELT saw, in a few files for each quarter hour, published about an hour later.
          No request limit, about 5 MB for each hour of news.
  search  The last 30 days for one country in one small request, but very few requests are allowed.

Times are the ones GDELT gives an article: usually its publication, sometimes when GDELT first saw it.
"""
from __future__ import annotations

import gzip
import json
from datetime import datetime
from urllib.parse import urlencode

import pandas as pd

from ..http import FetchError, Http

NAME = "GDELT headlines"
SEARCH = "https://api.gdeltproject.org/api/v2/doc/doc"
LISTS = "https://data.gdeltproject.org/gdeltv3/gal"
COLUMNS = ["country", "title", "url", "domain", "seen_at"]
CLIENT = {"retries": 2, "timeout": 30}
STEP = pd.Timedelta(minutes=15)
DELAY = pd.Timedelta(minutes=55)   # a quarter hour is not worth asking for sooner than this


def quarter(start: pd.Timestamp, http: Http) -> list[tuple] | None:
    """The English articles of one quarter hour as (title, address, time), or None if no file is published for it.
    GDELT names its files after the minute they were made: one, two or three minutes past the quarter hour."""
    out = None
    for minute in (1, 2, 3):
        made = start + pd.Timedelta(minutes=minute)
        try:
            body = http.get_bytes(f"{LISTS}/{made:%Y%m%d%H%M}00.gal.json.gz")
        except FetchError as e:
            if e.status == 404:
                continue
            raise
        out = (out or []) + parse_list(body, made)
    return out


def parse_list(body: bytes, made: pd.Timestamp) -> list[tuple]:
    try:
        lines = gzip.decompress(body).decode("utf-8", "replace").split("\n")
    except (OSError, EOFError) as e:
        raise FetchError(f"GDELT: unreadable file ({type(e).__name__})") from None
    out = []
    for line in lines:
        try:
            a = json.loads(line)
            if a["lang"] == "en":
                # Some sites give local time as if it were UTC, which would put their articles in the future.
                when = min(datetime.fromisoformat(a["date"][:19]), made.to_pydatetime())
                out.append((a["title"], a["url"], when))
        except (ValueError, KeyError, TypeError):
            continue   # one bad line must not lose the others
    return [x for x in out if isinstance(x[0], str) and isinstance(x[1], str)]


def search_url(country: str, news: dict) -> str:
    places = " OR ".join(f"domainis:{site}" for site in news["search"])
    return f"{SEARCH}?" + urlencode({
        "query": f'"{news["names"][country][0]}" ({places})', "mode": "artlist", "format": "json",
        "maxrecords": 250, "timespan": f"{news['days']}d", "sort": "datedesc"})


def search(country: str, http: Http, news: dict) -> list[tuple]:
    # No quick second try: GDELT answers that by refusing for longer. headlines.py waits instead.
    return parse_search(http.live(search_url(country, news), retries=0))


def parse_search(text: str) -> list[tuple]:
    """GDELT reports its errors as plain text with status 200."""
    try:
        articles = json.loads(text)
    except ValueError:
        raise FetchError(f"GDELT: {' '.join(text.split())[:80] or 'empty reply'}") from None
    try:
        return [(a["title"], a["url"], datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ"))
                for a in articles.get("articles", [])]
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise FetchError(f"GDELT: unexpected format ({type(e).__name__})") from None
