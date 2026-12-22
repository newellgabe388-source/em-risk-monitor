"""Geopolitical index file and headlines."""
import io
import json

import httpx
import numpy as np
import pandas as pd
import pytest

from app import config, derive, service, store
from app.providers import gdelt, gpr
from app.providers.base import frame
from tests.test_data import http

NEWS = {"days": 30, "publishers": ["bbc.com", "apnews.com"], "names": {"BRA": ["Brazil", "Brazilian"], "POL": ["Poland"]},
        "topics": ["inflation", "election"]}


def article(title, url="https://www.bbc.com/a"):
    return {"title": title, "url": url, "seendate": "20261201T053000Z"}


def test_gpr_file_keeps_provenance_and_reports_a_missing_country():
    months = pd.to_datetime(["1984-12-01", "2026-10-01", "2026-11-01"])
    f = io.BytesIO()
    pd.DataFrame({"month": months, "GPRC_BRA": [9.0, 0.1, 0.2]}).to_stata(
        f, write_index=False, convert_dates={"month": "tm"}, time_stamp=pd.Timestamp("2026-12-01 10:00"))
    df, errors = gpr.parse(f.getvalue(), ["BRA", "XXX"])
    assert df["obs_date"].tolist() == [pd.Timestamp("2026-10-31"), pd.Timestamp("2026-11-30")]
    assert df["value"].tolist() == [0.1, 0.2] and set(df["published_at"]) == {"2026-12-01"}
    assert errors == ["no series for XXX"]


def test_geopolitical_ratio_compares_three_months_with_the_ten_years_before():
    s = pd.Series([1.0] * 120 + [2.0, 3.0, 4.0], pd.date_range("2016-01-31", periods=123, freq="ME"))
    out = derive.geopolitical_risk(s)
    assert out.iloc[-1] == pytest.approx(3) and np.isnan(out.iloc[-2])


def test_headlines_need_the_country_a_topic_and_a_listed_publisher():
    body = json.dumps({"articles": [
        article("Brazil inflation slows , bank says"), article("BRAZIL INFLATION SLOWS, BANK SAYS", "https://apnews.com/b"),
        article("Brazil wins the cup"), article("Election in Peru"), article("Brazil election", "https://notbbc.com/x"),
        article("Brazil election", "https://bbc.com.evil.test/x"), article("Brazil election", "javascript:alert(1)//bbc.com")]})
    rows = gdelt.parse(body, "BRA", NEWS)
    assert [(r["title"], r["domain"]) for r in rows] == [("Brazil inflation slows, bank says", "bbc.com")]
    assert rows[0]["seen_at"] == pd.Timestamp("2026-12-01 05:30")


def test_news_gives_up_early_and_caches_no_failure(tmp_path):
    calls = []

    def busy(_):
        calls.append(1)
        return httpx.Response(200, text="Please limit requests to one every 5 seconds")
    news = NEWS | {"names": {c.iso3: [c.name] for c in config.countries()}}
    df, errors = gdelt.fetch(config.countries(), http(tmp_path, busy), news)
    assert df.empty and len(calls) == 3 and "stopped" in errors[-1] and "Please limit" in errors[0]
    assert not list((tmp_path / "cache").iterdir())


def test_config_covers_every_country():
    assert set(config.news()["names"]) == {c.iso3 for c in config.countries()}


def test_headlines_are_added_kept_after_a_failure_and_expire(tmp_path):
    path, now = tmp_path / "x.duckdb", pd.Timestamp.now("UTC").tz_localize(None)
    rows = lambda *items: pd.DataFrame([dict(country=c, title=t, url=f"https://bbc.com/{t}", domain="bbc.com",
                                             seen_at=now - pd.Timedelta(days=d)) for c, t, d in items])
    store.save([], path, news=("GDELT headlines", rows(("BRA", "a", 1), ("BRA", "b", 2), ("BRA", "c", 3), ("POL", "old", 100)), []))
    store.save([], path, news=("GDELT headlines", rows()[:0], ["busy"]))
    news = store.load_news(path)
    assert news["title"].tolist() == ["a", "b", "c"]
    obs, log = store.load(path)
    s = service.Service.__new__(service.Service)
    s.news, s.obs, s.log, s.countries = news, frame([]).assign(retrieved_at=None), log, config.countries()
    assert [h["title"] for h in s.headlines(per_country=2)] == ["a", "b"] and s.headlines("POL") == []
    source = s.sources()[0]
    assert (source["status"], source["affects_scores"], source["observations"]) == ("failed", False, 3)
