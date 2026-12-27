"""Which headlines are kept, and when GDELT is asked for more:  python -m app.headlines  (from backend/)

Context only: headlines never affect a score.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

from . import store
from .config import countries, data_dir, news as settings
from .http import FetchError, Http
from .providers import gdelt

FIRST_WAIT = pd.Timedelta(minutes=30)   # after one refused search. Each further refusal doubles it, up to 16 hours
GAP = pd.Timedelta(hours=3)             # a quarter hour still missing from the lists after this will not come
LOG_EVERY = pd.Timedelta(hours=6)

_collecting = threading.Lock()


# ---- which headlines ---------------------------------------------------------------------------

def words(items: list[str], flags: int = 0) -> re.Pattern:
    """Whole words only. A star at the end of a word accepts any ending."""
    return re.compile(rf"\b(?:{'|'.join(re.escape(w).replace(re.escape('*'), r'\w*') for w in items)})(?!\w)", flags)


class Rules:
    """The rules in config/news.yaml, ready to apply to a title and an address. Pure."""

    def __init__(self, news: dict):
        self.days = news["days"]
        self.sites = news["publishers"]
        self.names = {iso3: words(names) for iso3, names in news["names"].items()}   # capitals matter: Turkey, not turkey
        self.topics = {factor: words(topic, re.I) for factor, topic in news["topics"].items()}
        self.skip = words(news["skip"], re.I)
        self.labels = words([*news["labels"], *self.sites.values()], re.I)

    def site(self, url: str) -> str | None:
        try:
            parts = urlsplit(url)
            host = parts.hostname or ""
        except ValueError:
            return None
        if parts.scheme not in ("http", "https"):
            return None
        return next((s for s in self.sites if host == s or host.endswith(f".{s}")), None)

    def clean(self, title: str) -> str:
        """Undo the spaces GDELT's search puts around punctuation, and drop the site's name and section from the end.
        Nothing else is changed: these are quotations."""
        title = re.sub(r"\s+([,.;:!?%)\]])", r"\1", " ".join(title.split()))
        title = re.sub(r"([(\[$])\s+", r"\1", title)
        while (m := re.match(r"(.+)\s[|–—-]\s+(.+)$", title)) and self.labels.fullmatch(m[2]):
            title = m[1].rstrip(" |–—-")
        return title

    def countries(self, title: str) -> list[str]:
        return [iso3 for iso3, names in self.names.items() if names.search(title)]

    def topic(self, title: str) -> tuple[str | None, int]:
        """The risk factor with the most matching words, and how many different words matched in all."""
        if self.skip.search(title):
            return None, 0
        found = {factor: len({w.casefold() for w in topic.findall(title)}) for factor, topic in self.topics.items()}
        best = max(found, key=found.get)
        return (best, sum(found.values())) if found[best] else (None, 0)

    def rows(self, articles, only: str | None = None) -> list[dict]:
        """`articles` holds (title, address, time). One row for each country a headline names."""
        out, seen = [], set()
        for title, url, seen_at in articles:
            site = self.site(url)
            if site is None:
                continue
            title = self.clean(title)
            if title.casefold() in seen or self.topic(title)[0] is None:
                continue
            seen.add(title.casefold())
            out += [{"country": iso3, "title": title, "url": url, "domain": site, "seen_at": seen_at}
                    for iso3 in self.countries(title) if only in (None, iso3)]
        return out


# Topics that speak to investment risk. A political story can still appear on a country page;
# the Overview prefers one of these when the newest day has both.
INVESTMENT = {"monetary", "market", "sovereign", "macro", "external"}


def ranked(news: pd.DataFrame, rules: Rules, today: pd.Timestamp) -> pd.DataFrame:
    """Apply the current rules to stored headlines. Newest day first; within a day, those touching most risk topics first."""
    news = news[news["seen_at"] >= today - pd.Timedelta(days=rules.days)]
    news = news.assign(title=[rules.clean(t) for t in news["title"]])
    found = [rules.topic(t) if rules.site(u) and c in rules.countries(t) else (None, 0)
             for c, t, u in zip(news["country"], news["title"], news["url"])]
    news = news.assign(topic=[f[0] for f in found], hits=[f[1] for f in found])
    news = news[news["topic"].notna()]
    if news.empty:
        return news
    age = (news["seen_at"].max() - news["seen_at"]) // pd.Timedelta(days=1)
    return news.assign(age=age).sort_values(["age", "hits", "seen_at", "title"], ascending=[True, False, False, True])


def featured(news: pd.DataFrame) -> pd.Series | None:
    """The headline for the Overview: an investment topic from the newest day, otherwise the first ranked story."""
    if news.empty:
        return None
    newest = news[news["age"] == news["age"].min()] if "age" in news else news
    preferred = newest[newest["topic"].isin(INVESTMENT)]
    return (preferred if not preferred.empty else news).iloc[0]


def distinct(titles) -> list[bool]:
    """False for a title that tells a story already told above it: at least 60% of the shorter one's words are shared."""
    kept, out = [], []
    for title in titles:
        # Five letters are enough to match "resigns" with "resignation" and "Malaysia" with "Malaysian".
        stems = {w[:5] for w in re.findall(r"[^\W\d_]{4,}", title.casefold())}
        new = not any(len(stems & k) >= 0.6 * min(len(stems), len(k)) for k in kept)
        if new:
            kept.append(stems)
        out.append(new)
    return out


# ---- when to ask -------------------------------------------------------------------------------

@dataclass
class State:
    """What was asked of GDELT, and when. It has a file of its own because a change to the database reloads every open page."""
    checked: str = ""                                       # the last round that worked
    read_until: str = ""                                    # the last quarter hour read from the article lists
    markets: list[str] = field(default_factory=list)        # the markets that were looked for in them
    asked: dict[str, str] = field(default_factory=dict)     # each country's last search
    refusals: int = 0                                       # searches refused in a row
    wait_until: str = ""                                    # no search before this time

    @staticmethod
    def path() -> Path:
        return data_dir() / "headlines.json"

    @classmethod
    def load(cls) -> State:
        try:
            return cls(**json.loads(cls.path().read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return cls()   # without this file the lists are read again, which does no harm

    def save(self) -> None:
        part = self.path().with_suffix(".part")
        part.write_text(json.dumps(asdict(self), indent=1), encoding="utf-8")
        os.replace(part, self.path())


def read_lists(state: State, rules: Rules, http: Http, now: pd.Timestamp, hours: float) -> tuple[list[dict], str | None]:
    """Every quarter hour since the last round, but no more than `hours` back. Returns rows and a problem, if any."""
    rows = []
    start = (now - pd.Timedelta(hours=hours)).ceil(gdelt.STEP)
    if state.read_until:
        start = max(start, pd.Timestamp(state.read_until) + gdelt.STEP)
    for quarter in pd.date_range(start, (now - gdelt.DELAY).floor(gdelt.STEP), freq=gdelt.STEP):
        try:
            articles = gdelt.quarter(quarter, http)
        except FetchError as e:
            return rows, f"article lists: {e}"
        if articles is None and now - quarter < GAP:
            continue   # late rather than missing, so the next round tries again
        rows += rules.rows(articles or [])
        state.read_until = quarter.isoformat()
    return rows, None


def search_next(state: State, rules: Rules, http: Http, now: pd.Timestamp, news: dict) -> tuple[list[dict], str | None]:
    """Search for one country only: the one asked longest ago. A refusal doubles the wait before the next search."""
    if state.wait_until and now < pd.Timestamp(state.wait_until):
        return [], None
    iso3 = min(rules.names, key=lambda c: state.asked.get(c, ""))
    state.asked[iso3] = now.isoformat()
    try:
        rows = rules.rows(gdelt.search(iso3, http, news), only=iso3)
    except FetchError as e:
        state.refusals += 1
        state.wait_until = (now + FIRST_WAIT * 2 ** min(state.refusals - 1, 5)).isoformat()
        return [], f"search for {iso3}: {e}"
    state.refusals, state.wait_until = 0, ""
    return rows, None


def collect(http: Http | None = None, now: pd.Timestamp | None = None) -> tuple[str, pd.DataFrame, list[str]]:
    """One round of both routes. Meant to be called every few minutes: it asks only for what is new, and writes to
    the database only if there is something to add. Returns the new rows like a provider does."""
    now = (now or pd.Timestamp.now("UTC").tz_localize(None)).floor("s")
    news, rules = settings(), Rules(settings())
    http = http or Http(None, **gdelt.CLIENT)
    with _collecting:
        state, stored = State.load(), store.load_news()
        if stored.empty or set(rules.names) - set(state.markets):
            state.read_until = ""   # a new database or a new market: read the lists again
        state.markets = list(rules.names)
        lists_on = news["catch_up_hours"] > 0
        listed, problem = read_lists(state, rules, http, now, news["catch_up_hours"])
        # If the lists cannot be reached either, the network is down. That is not a refusal.
        found, refusal = ([], None) if problem else search_next(state, rules, http, now, news)
        if not lists_on:
            problem = refusal
        rows = pd.DataFrame(listed + found, columns=gdelt.COLUMNS).drop_duplicates(["country", "url"])
        known = set(zip(stored["country"], stored["url"]))
        rows = rows.loc[[key not in known for key in zip(rows["country"], rows["url"])]]   # .loc keeps the columns if there are no rows
        problems = [problem] if problem else []
        last = store.last_run(gdelt.NAME)
        if len(rows) or last is None or (last[1] == "ok") == bool(problems) or now - last[0] > LOG_EVERY:
            store.save([], news=(gdelt.NAME, rows, problems), keep_days=news["keep_days"])
        if not problems:
            state.checked = now.isoformat()
        state.save()   # last, so that a failed write above is tried again
    return gdelt.NAME, rows, problems


def main() -> int:
    if not store.db_path().exists():
        print("No data yet. Run the refresh command first.")
        return 1
    try:
        _, rows, problems = collect()
        stored = store.load_news()
    except store.DataFileError as e:
        print(e)
        return 1
    state, total = State.load(), stored["country"].value_counts()
    new = rows["country"].value_counts()
    for c in countries():
        print(f"{c.name:14} {total.get(c.iso3, 0):5} headlines, {new.get(c.iso3, 0)} new")
    for p in problems:
        print(f"  - {p}")
    if state.wait_until:
        print(f"GDELT refused the last search. The next one waits until {pd.Timestamp(state.wait_until):%d %b %H:%M} UTC.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
