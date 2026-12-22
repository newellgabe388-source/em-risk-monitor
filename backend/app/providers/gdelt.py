"""Headlines from the GDELT DOC API (no key). Context only: headlines never affect a score.

GDELT matches the whole article, so passing mentions slip through. We keep an item only if its headline
names the country and a topic from config/news.yaml, and its publisher is on the list there.
GDELT gives the time it first saw an article, not the time of publication.
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlencode, urlsplit

import pandas as pd

from ..http import FetchError, Http

NAME = "GDELT headlines"
BASE = "https://api.gdeltproject.org/api/v2/doc/doc"
COLUMNS = ["country", "title", "url", "domain", "seen_at"]
# GDELT asks for at most one request every five seconds.
CLIENT = {"min_interval": 6, "retries": 1}


def url_for(country: str, news: dict) -> str:
    places = " OR ".join(f"domainis:{d}" for d in news["publishers"])
    return f"{BASE}?" + urlencode({
        "query": f'"{news["names"][country][0]}" ({places})', "mode": "artlist", "format": "json",
        "maxrecords": 250, "timespan": f"{news['days']}d", "sort": "datedesc"})


def mentions(title: str, words: list[str]) -> bool:
    return re.search(rf"\b({'|'.join(map(re.escape, words))})\b", title, re.I) is not None


def tidy(title: str) -> str:
    """GDELT puts spaces around punctuation. Undo that and change nothing else."""
    title = re.sub(r"\s+([,.;:!?%)\]])", r"\1", " ".join(title.split()))
    return re.sub(r"([(\[$])\s+", r"\1", title)


def publisher(url: str, allowed: list[str]) -> str | None:
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https"):
        return None
    return next((d for d in allowed if host == d or host.endswith(f".{d}")), None)


def parse(text: str, country: str, news: dict) -> list[dict]:
    try:
        articles = json.loads(text).get("articles", [])
    except ValueError:
        raise FetchError(f"GDELT: {' '.join(text.split())[:80] or 'empty reply'}") from None
    rows, seen = [], set()
    for a in articles:
        title, domain = tidy(a["title"]), publisher(a["url"], news["publishers"])
        if domain and title.lower() not in seen and mentions(title, news["names"][country]) \
                and mentions(title, news["topics"]):
            seen.add(title.lower())
            rows.append({"country": country, "title": title, "url": a["url"], "domain": domain,
                         "seen_at": pd.to_datetime(a["seendate"], format="%Y%m%dT%H%M%SZ")})
    return rows


def fetch(countries, http: Http, news: dict):
    rows, errors, in_a_row = [], [], 0
    for c in countries:
        if c.iso3 not in news["names"]:
            errors.append(f"{c.iso3}: no search names in config/news.yaml")
            continue
        url = url_for(c.iso3, news)
        try:
            rows += parse(http.get(url), c.iso3, news)
            in_a_row = 0
        except (FetchError, KeyError, TypeError, ValueError, AttributeError) as e:
            http.forget(url)
            errors.append(f"{c.iso3}: {e if isinstance(e, FetchError) else f'unexpected format ({type(e).__name__})'}")
            in_a_row += 1
            if in_a_row == 3:
                errors.append("stopped after three failures in a row")
                break
    return pd.DataFrame(rows, columns=COLUMNS), errors
