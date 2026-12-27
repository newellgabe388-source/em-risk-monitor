"""Geopolitical index file, and headlines: which are kept, and how GDELT is asked for them."""
import gzip
import io
import json
from datetime import datetime

import httpx
import numpy as np
import pandas as pd
import pytest

from app import config, derive, headlines, service, store
from app.http import FetchError
from app.providers import gdelt, gpr
from tests.synthetic import SOURCE, build
from tests.test_data import http

NEWS = {"days": 30, "publishers": {"bbc.com": "BBC News", "apnews.com": "AP News", "thejakartapost.com": "The Jakarta Post"},
        "search": ["bbc.com"], "labels": ["Economy", "Türkiye News", "Morning Call, * *", "* Market Report, * *"], "skip": ["New Mexico", "cricket*"],
        "names": {"BRA": ["Brazil", "Brazilian"], "POL": ["Poland", "Polish"], "MEX": ["Mexico"], "IDN": ["Indonesia", "Jakarta"]},
        "topics": {"monetary": ["inflation"], "macro": ["econom*"], "political": ["election*", "court"]}}
RULES = headlines.Rules(NEWS)
NOW = pd.Timestamp.now("UTC").tz_localize(None).floor("h")   # stored headlines expire by the real clock


# ---- geopolitical index ------------------------------------------------------------------------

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


# ---- which headlines ---------------------------------------------------------------------------

def kept(*articles):
    return [(r["country"], r["title"]) for r in RULES.rows([(t, u, NOW) for t, u in articles])]


def test_headlines_need_the_country_a_topic_and_a_listed_publisher():
    bbc = "https://www.bbc.com/a"
    assert kept(("Brazil inflation slows , bank says", bbc), ("BRAZIL INFLATION SLOWS, BANK SAYS", "https://apnews.com/b"),
                ("Brazil wins the cup", bbc), ("Election in Peru", bbc), ("Brazil election", "https://notbbc.com/x"),
                ("Brazil election", "https://bbc.com.evil.test/x"), ("Brazil election", "javascript:alert(1)//bbc.com"),
                ("Brazil election", "https://[bad")) == [("BRA", "Brazil inflation slows, bank says")]
    assert kept(("Brazil and Poland compare economies", bbc)) == [("BRA", "Brazil and Poland compare economies"),
                                                                  ("POL", "Brazil and Poland compare economies")]


def test_words_that_only_look_like_a_country_do_not_count():
    url = "https://www.bbc.com/a"
    assert kept(("New Mexico election results", url), ("How to polish your economics essay", url),
                ("Brazil cricketers in court", url), ("Brazil courtesy visit", url)) == []


def test_only_the_site_name_and_its_sections_are_cut_from_a_title():
    assert RULES.clean("Fuel bill may rise next year - Economy - The Jakarta Post") == "Fuel bill may rise next year"
    assert RULES.clean("Court rules on budget | BBC News") == "Court rules on budget"
    assert RULES.clean("Economy will recover - PM | BBC News") == "Economy will recover - PM"
    assert RULES.clean("Mexico Stocks Rise as Inflation Jumps | Mexico Market Report, Dec 23") == "Mexico Stocks Rise as Inflation Jumps"
    assert RULES.clean("How India could be affected | Explained") == "How India could be affected | Explained"
    # Otherwise the paper's own name would make every headline one about Indonesia.
    assert kept(("Thai election called - The Jakarta Post", "https://www.thejakartapost.com/a")) == []


def test_a_headline_is_filed_under_the_risk_factor_it_mentions_most():
    assert RULES.topic("Brazil economy: economists see election risk") == ("macro", 3)
    assert RULES.topic("Inflation decides the election") == ("monetary", 2)     # a tie goes to the first group
    assert RULES.topic("Carnival begins") == (None, 0)


def test_a_story_is_listed_once():
    # 4 of the 5 word stems in the second title are in the first (80%). In the third it is 1 of 5.
    assert headlines.distinct(["Malaysia's defence minister confirms resignation", "Malaysian defence minister resigns today",
                               "Malaysia retail sales growth improves"]) == [True, False, True]


def test_stored_headlines_follow_the_current_rules_and_order():
    rows = pd.DataFrame([dict(country=c, title=t, url=f"https://bbc.com/{n}", domain="bbc.com", seen_at=NOW - pd.Timedelta(hours=h))
                         for n, (c, t, h) in enumerate([
                             ("BRA", "Brazil election nears", 1), ("BRA", "Brazil election and inflation worry economists", 20),
                             ("BRA", "Brazil court rules on economy and inflation", 30), ("BRA", "Brazil carnival", 2),
                             ("BRA", "Poland election", 2), ("BRA", "Brazil inflation", 24 * 40)])])
    out = headlines.ranked(rows, RULES, NOW)
    assert out["url"].str[-1].tolist() == ["1", "0", "2"] and out["topic"].tolist() == ["monetary", "political", "monetary"]
    # The newest day has a political story and a monetary one: the Overview takes the monetary one.
    mixed = headlines.ranked(pd.DataFrame([
        dict(country="BRA", title="Brazil election nears", url="https://bbc.com/p", domain="bbc.com", seen_at=NOW),
        dict(country="BRA", title="Brazil inflation slows", url="https://bbc.com/m", domain="bbc.com", seen_at=NOW - pd.Timedelta(hours=2)),
    ]), RULES, NOW)
    assert headlines.featured(mixed)["url"] == "https://bbc.com/m"
    assert headlines.featured(mixed[mixed["topic"] == "political"])["url"] == "https://bbc.com/p"
    assert headlines.featured(mixed[:0]) is None
    assert headlines.ranked(rows[:0], RULES, NOW).empty
    tail = rows[:1].assign(title="Brazil election nears | Morning Call, Dec 23")
    assert headlines.ranked(tail, RULES, NOW)["title"].tolist() == ["Brazil election nears"]


def test_config_is_checked():
    raw = config.news()
    codes, factors = {c.iso3 for c in config.countries()}, {c.id for c in config.model().categories}
    assert config.parse_news(raw, factors, codes) is raw
    for bad in ({"topics": {}}, {"names": {}}, {"search": ["example.org"]}):
        with pytest.raises(ValueError, match="news.yaml"):
            config.parse_news(raw | bad, factors, codes)


# ---- GDELT's answers ---------------------------------------------------------------------------

def packed(*articles):
    return gzip.compress("\n".join(a if isinstance(a, str) else json.dumps(a) for a in articles).encode())


def article(title="Brazil election", url="https://www.bbc.com/a", date="2026-12-01T05:30:00.000Z", lang="en"):
    return {"title": title, "url": url, "date": date, "lang": lang}


def test_article_lists_keep_english_and_no_time_in_the_future():
    made = pd.Timestamp("2026-12-01 06:01")
    rows = gdelt.parse_list(packed(article(), article(lang="es"), '{"title": "cut o', article(title=None), article(date="soon"),
                                   article("Later", date="2026-12-01T11:00:00.000Z"), "[]", ""), made)
    assert rows == [("Brazil election", "https://www.bbc.com/a", datetime(2026, 12, 1, 5, 30)),
                    ("Later", "https://www.bbc.com/a", datetime(2026, 12, 1, 6, 1))]
    with pytest.raises(FetchError, match="unreadable"):
        gdelt.parse_list(b"<html>", made)


def test_search_reads_times_and_reports_errors_sent_as_success():
    body = json.dumps({"articles": [{"title": "T", "url": "https://bbc.com/a", "seendate": "20261201T053000Z"}]})
    assert gdelt.parse_search(body) == [("T", "https://bbc.com/a", datetime(2026, 12, 1, 5, 30))]
    assert gdelt.parse_search("{}") == []
    for bad, message in (("Please limit requests", "Please limit"), ("", "empty"), ("[]", "unexpected"),
                         ('{"articles": [{}]}', "unexpected")):
        with pytest.raises(FetchError, match=message):
            gdelt.parse_search(bad)


# ---- when GDELT is asked -----------------------------------------------------------------------

class Gdelt:
    """Stands in for GDELT. `files` holds the articles for each quarter hour, `answer` the reply to a search."""

    def __init__(self, files=None, status=200, answer='{"articles": []}'):
        self.files, self.status, self.answer = files or {}, status, answer
        self.searches, self.read, self.down = [], [], False

    def __call__(self, request):
        if self.down:
            raise httpx.ConnectError("no network")
        if request.url.host == "api.gdeltproject.org":
            self.searches.append(request.url.params["query"].split('"')[1])
            return httpx.Response(self.status, text=self.answer)
        made = pd.to_datetime(request.url.path.split("/")[-1][:14], format="%Y%m%d%H%M%S")
        articles = self.files.get(made - pd.Timedelta(minutes=1))
        if articles is None:
            return httpx.Response(404)
        self.read.append(made.floor("15min"))
        return httpx.Response(200, content=packed(*articles))


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    store.save([(SOURCE, build(NOW.normalize()), [])])
    return tmp_path


def rounds(tmp_path, site, *times):
    return [headlines.collect(http(tmp_path, site), t)[1] for t in times]


def lists(start, count):
    """One Brazilian article for each of `count` quarter hours."""
    return {start + k * gdelt.STEP: [article(f"Brazil election update {k}", f"https://www.bbc.com/{k}", (start + k * gdelt.STEP).isoformat())]
            for k in range(count)}


def test_searches_take_turns_one_country_at_a_time(folder):
    site = Gdelt()
    rounds(folder, site, *(NOW + pd.Timedelta(minutes=15 * k) for k in range(12)))
    first = [names[0] for names in config.news()["names"].values()]
    assert len(set(first)) == len(first) and site.searches == (first + first)[:12]


def test_each_refused_search_doubles_the_wait(folder):
    site = Gdelt(status=429)
    state = lambda: headlines.State.load()
    rounds(folder, site, NOW)
    assert len(site.searches) == 1 and pd.Timestamp(state().wait_until) == NOW + pd.Timedelta(minutes=30)
    rounds(folder, site, NOW + pd.Timedelta(minutes=29))
    assert len(site.searches) == 1                      # too early, so GDELT is left alone
    rounds(folder, site, NOW + pd.Timedelta(minutes=30))
    assert pd.Timestamp(state().wait_until) == NOW + pd.Timedelta(minutes=90)      # 30 + 60
    # The next country, so that no market blocks the others.
    assert site.searches == [names[0] for names in config.news()["names"].values()][:2]
    many = headlines.State(refusals=5000)
    headlines.search_next(many, headlines.Rules(config.news()), http(folder, site), NOW, config.news())
    assert pd.Timestamp(many.wait_until) == NOW + pd.Timedelta(hours=16)
    site.status = 200
    rounds(folder, site, NOW + pd.Timedelta(minutes=90))
    assert (state().refusals, state().wait_until) == (0, "")


def test_a_refused_search_is_not_a_failed_source_while_the_lists_work(folder):
    [new] = rounds(folder, Gdelt(lists(NOW - pd.Timedelta(hours=2), 3), status=429), NOW)
    assert new["country"].tolist() == ["BRA"] * 3 and store.last_run(gdelt.NAME)[1] == "ok"


def test_lists_are_read_once_and_a_late_file_is_tried_again(folder):
    start = NOW - pd.Timedelta(hours=2)                  # files are asked for once they are 55 minutes old
    site = Gdelt(lists(start, 4))
    late = start + 4 * gdelt.STEP                        # an hour old and not published yet
    rounds(folder, site, NOW, NOW + pd.Timedelta(minutes=5))
    assert site.read == [start + k * gdelt.STEP for k in range(4)]
    site.files |= lists(late, 1)
    rounds(folder, site, NOW + pd.Timedelta(minutes=10))
    assert site.read[4:] == [late] and headlines.State.load().read_until == late.isoformat()


def test_a_file_that_never_came_is_given_up_after_three_hours(folder):
    rounds(folder, Gdelt(), NOW)
    # The last quarter hour at least three hours old. Younger ones may still come.
    assert pd.Timestamp(headlines.State.load().read_until) == NOW - pd.Timedelta(hours=3)


def test_an_outage_resumes_where_it_stopped_and_is_not_a_refusal(folder):
    site = Gdelt(lists(NOW - pd.Timedelta(hours=2), 5))
    site.down = True
    rounds(folder, site, NOW)
    state = headlines.State.load()
    assert store.last_run(gdelt.NAME)[1] == "failed" and (state.refusals, state.asked, state.read_until, state.checked) == (0, {}, "", "")
    site.down = False
    [new] = rounds(folder, site, NOW + pd.Timedelta(minutes=5))
    assert len(new) == 5 and store.last_run(gdelt.NAME)[1] == "ok"


def test_nothing_new_leaves_the_database_alone(folder):
    site = Gdelt(lists(NOW - pd.Timedelta(hours=2), 1))
    rounds(folder, site, NOW)
    before = service.revision()
    rounds(folder, site, NOW + pd.Timedelta(minutes=5), NOW + pd.Timedelta(minutes=10))
    assert service.revision() == before
    # A deleted database is filled again, although the lists were read before.
    store.db_path().unlink()
    store.save([(SOURCE, build(NOW.normalize()), [])])
    assert len(rounds(folder, site, NOW + pd.Timedelta(minutes=15))[0]) == 1


def test_a_new_market_is_looked_for_in_lists_that_were_already_read(folder, monkeypatch):
    news = config.news()
    site = Gdelt({NOW - pd.Timedelta(hours=2): [article(), article("Taiwan election", "https://www.bbc.com/b")]})
    monkeypatch.setattr(headlines, "settings", lambda: news | {"names": {c: n for c, n in news["names"].items() if c != "TWN"}})
    before = rounds(folder, site, NOW)
    monkeypatch.setattr(headlines, "settings", lambda: news)
    after = rounds(folder, site, NOW + pd.Timedelta(minutes=5), NOW + pd.Timedelta(minutes=10))
    assert [r["country"].tolist() for r in before + after] == [["BRA"], ["TWN"], []]


def test_only_the_search_is_used_when_the_lists_are_switched_off(folder, monkeypatch):
    monkeypatch.setattr(headlines, "settings", lambda: config.news() | {"catch_up_hours": 0})
    site = Gdelt(lists(NOW - pd.Timedelta(hours=2), 3), status=429)
    rounds(folder, site, NOW)
    assert site.read == [] and store.last_run(gdelt.NAME)[1] == "failed"


# ---- storage and display -----------------------------------------------------------------------

def stored(*items):
    return pd.DataFrame([dict(country=c, title=t, url=f"https://bbc.com/{n}", domain="bbc.com", seen_at=NOW - pd.Timedelta(days=d))
                         for n, (c, t, d) in enumerate(items)], columns=gdelt.COLUMNS)


def test_headlines_are_added_kept_after_a_failure_and_expire(folder):
    store.save([], news=(gdelt.NAME, stored(("BRA", "Brazil inflation slows", 1), ("BRA", "Brazil court blocks tax reform", 2),
                                            ("POL", "Poland election", 100)), []))
    store.save([], news=(gdelt.NAME, stored(), ["busy"]))
    assert store.load_news()["country"].tolist() == ["BRA", "BRA"]
    s = service.current()
    assert [(h["title"], h["publisher"], h["topic"]) for h in s.headlines("BRA")] == [
        ("Brazil inflation slows", "BBC News", "Monetary"), ("Brazil court blocks tax reform", "BBC News", "Political")]
    rows = {c["iso3"]: c["headline"] for c in s.overview()["countries"]}
    assert rows["BRA"]["title"] == "Brazil inflation slows" and rows["POL"] is None
    source = next(x for x in s.sources() if x["source"] == gdelt.NAME)
    assert (source["status"], source["affects_scores"], source["observations"]) == ("failed", False, 2)


def test_the_overview_picks_by_topics_and_a_country_page_lists_by_time(folder):
    """An hour old with one topic word, against five hours old with two."""
    store.save([], news=(gdelt.NAME, stored(("BRA", "Brazil election nears", 1 / 24),
                                            ("BRA", "Brazil inflation up before court ruling", 5 / 24)), []))
    s = service.current()
    assert next(c for c in s.overview()["countries"] if c["iso3"] == "BRA")["headline"]["title"] == "Brazil inflation up before court ruling"
    assert [n["title"] for n in s.country("BRA")["news"]] == ["Brazil election nears", "Brazil inflation up before court ruling"]


def test_a_save_by_another_program_is_not_lost(folder, monkeypatch):
    """The server and `make refresh` can save at the same moment. Each works on a copy, so the later one could undo the other."""
    write, other = store._write, []

    def slow(results, path, tmp, news, keep_days):
        write(results, path, tmp, news, keep_days)
        if not other:
            other.append(1)
            copy = path.with_name("other.tmp")
            write([], path, copy, (gdelt.NAME, stored(("BRA", "Brazil inflation slows", 1)), []), keep_days)
            copy.replace(path)
    monkeypatch.setattr(store, "_write", slow)
    store.save([("IMF", build(NOW.normalize())[:0], ["down"])])
    assert len(store.load_news()) == 1 and store.last_run("IMF")[1] == "failed"
