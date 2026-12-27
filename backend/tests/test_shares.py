"""From fund filings to the Equity markets page and the three portfolio modes. The filings here are made up, in the layout of the real ones."""
import csv
import io
from datetime import date

import httpx
import numpy as np
import pandas as pd
import pytest
import yaml
from fastapi.testclient import TestClient

from app import config, equity, main, service, shares, store, verify
from app.http import FetchError, Http
from app.providers import sec, treasury
from tests.synthetic import SOURCE, build

TODAY = pd.Timestamp("2026-12-20")
LOG = pd.DataFrame(columns=["run_at", "source", "status", "rows", "errors"])
HEADER = {"X-Requested-By": "em-risk-monitor"}


# ---- filings ---------------------------------------------------------------------------------

FEED = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>x</title>
<entry><content type="text/xml"><accession-number>0002-25-000009</accession-number><filing-date>2025-09-26</filing-date></content></entry>
<entry><content type="text/xml"><accession-number>0002-25-000004</accession-number><filing-date>2025-06-27</filing-date></content></entry></feed>"""

SHARE = """<invstOrSec><name>{name}</name><identifiers><isin value="{isin}"/></identifiers><balance>{shares}</balance>{money}<valUSD>{usd}</valUSD>
<pctVal>{part}</pctVal><assetCat>{kind}</assetCat><invCountry>{country}</invCountry></invstOrSec>"""


def share(name, country, part, kind="EC", isin="X", shares=10, usd=100, money="<curCd>USD</curCd>"):
    return SHARE.format(**locals())


def filing(held="", returns='rtn1="1.50" rtn2="-2.25" rtn3="0.75"'):
    return f"""<edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData><genInfo><repPdDate>2025-01-31</repPdDate></genInfo><fundInfo><returnInfo>
<monthlyTotReturns><monthlyTotReturn classId="C1" rtn1="9" rtn2="9" rtn3="9"/><monthlyTotReturn {returns} classId="C2"/></monthlyTotReturns></returnInfo></fundInfo>
<invstOrSecs>{held}</invstOrSecs></formData></edgarSubmission>""".encode()


def test_filings_come_oldest_first_and_give_three_months_each():
    assert sec.filings(FEED) == [("0002-25-000004", date(2025, 6, 27)), ("0002-25-000009", date(2025, 9, 26))]
    # The report is for January, so the three months reach back into the year before.
    assert sec.monthly(filing(), "C2") == {date(2024, 11, 30): 1.5, date(2024, 12, 31): -2.25, date(2025, 1, 31): 0.75}
    assert sec.monthly(filing(returns='rtn1="N/A" rtn2="N/A" rtn3="4"'), "C2") == {date(2025, 1, 31): 4}
    with pytest.raises(ValueError, match="share class"):
        sec.monthly(filing(), "C9")


def test_only_shares_count_and_receipts_go_to_the_companys_home():
    local = '<currencyConditional curCd="TWD" exchangeRt="30"/>'
    held = sec.positions(filing(share("Chips", "TW", 40, isin="T1", shares=100, usd=3500, money=local) + share("Alpha", "HK", 20) + share("Alpha", "US", 10)
                                + share("Beta", "US", 5, kind="EP") + share("Cash fund", "US", 25, kind="STIV")))
    assert [h["name"] for h in held] == ["Chips", "Alpha", "Alpha", "Beta"]
    assert held[0] == {"name": "Chips", "country": "TW", "isin": "T1", "currency": "TWD", "shares": 100, "usd": 3500, "share": 40, "per_usd": 30}
    # Of 75 in shares: 40 in Taiwan, 30 in China with the receipt, and 5 without a known country.
    assert sec.weights(held, {"TW": "TWN", "CN": "CHN"}) == pytest.approx({"TWN": 40 / 75 * 100, "CHN": 40, "other": 5 / 75 * 100})


def client_for(handler, folder, **kw):
    return Http(folder / "cache", transport=httpx.MockTransport(handler), sleep=lambda s: None, min_interval=0, **kw)


def test_a_fund_that_fails_loses_nothing_of_the_others(tmp_path, monkeypatch):
    monkeypatch.setenv("SEC_CONTACT", "")
    funds = {t: {"name": t, "index": "I", "cik": k, "series": f"S{k}", "class": "C2"} for k, t in enumerate(("AAA", "BBB", "VWO"), 1)}
    settings = {"funds": funds, "markets": {"CHN": "AAA", "TWN": "BBB"}, "benchmarks": {"ftse": "VWO"},
                "company": {"country": "TWN", "name": "Chips", "isin": "T1", "currency": "TWD", "fund": "VWO"}}
    monkeypatch.setattr(sec, "equity", lambda: settings)
    document = filing(share("Chips", "TW", 100, isin="T1", shares=100, usd=3500, money='<currencyConditional curCd="TWD" exchangeRt="30"/>'))

    def answer(request):
        if "CIK=S2" in str(request.url):
            return httpx.Response(200, text="<html>maintenance")
        return httpx.Response(200, content=FEED if "browse-edgar" in str(request.url) else document)
    df, errors = sec.fetch([c for c in config.countries() if c.iso3 in ("CHN", "TWN")], client_for(answer, tmp_path))
    assert [e.split(": unexpected format")[0] for e in errors] == ["BBB returns", "BBB Chips weight"]
    got = df.set_index(["country", "series"])["value"]
    assert got["CHN", "fund_return"].tolist() == [1.5, -2.25, 0.75] and ("TWN", "fund_return") not in got.index and len(got["VWO", "fund_return"]) == 3
    assert got["TWN", "company_usd"].iloc[-1] == 35 and got["TWN", "company_local"].iloc[-1] == 1050
    assert got["TWN", "fund_weight"] == 100 and ("TWN", "company_weight") not in got.index       # that one comes from the fund that failed
    assert df["source_url"].str.match(r"https://www\.sec\.gov/Archives/edgar/data/[13]/0002250000\d\d/0002-25-0000\d\d-index\.htm").all()


def test_a_download_can_stop_early_and_a_final_document_is_kept(tmp_path):
    calls = []

    def answer(request):
        calls.append(1)
        return httpx.Response(200, content=b"head</end>" + b"x" * 100)
    h = client_for(answer, tmp_path, ttl_hours=0)
    assert b"</end>" in h.get_bytes("https://x.test/a", hours=float("inf"), until=b"</end>")
    h.get_bytes("https://x.test/a", hours=float("inf"), until=b"</end>")
    assert len(calls) == 1
    h.get_bytes("https://x.test/a")                                    # the whole file is a different thing, and this one goes out of date at once
    h.get_bytes("https://x.test/a")
    assert len(calls) == 3


def test_treasury_yields_and_a_missing_year(tmp_path):
    assert treasury.parse(b'Date,"1 Mo","3 Mo"\n12/24/2026,3.9,4.01\n12/25/2026,,\n') == [(date(2026, 12, 24), 4.01)]
    h = client_for(lambda r: httpx.Response(404) if "/2020/" in str(r.url) else httpx.Response(200, text='Date,"3 Mo"\n01/02/2019,2\n'), tmp_path)
    df, errors = treasury.fetch([], h)
    assert df.empty and "2020" in errors[0]                            # a history with a hole is not used


# ---- the report ------------------------------------------------------------------------------

def test_levels_end_at_a_gap():
    months = pd.date_range("2026-01-31", periods=4, freq="ME")
    out = shares.levels_from_returns(pd.DataFrame({"A": [10.0, -10, 50, 0], "B": [5.0, np.nan, 20, 10]}, months))
    assert out["A"].tolist() == pytest.approx([100, 110, 99, 148.5, 148.5])
    assert out["B"].dropna().tolist() == pytest.approx([100, 120, 132]) and out["B"].first_valid_index() == months[1]


def test_report_by_hand():
    """Market A gains 1% a month and its currency loses 2% a month against the dollar in local units: rates 1, 1.02, 1.0404 ..."""
    months = pd.date_range("2020-12-31", periods=61, freq="ME")
    levels = pd.DataFrame({"A": 100 * 1.01 ** np.arange(61), "B": 100 * 1.02 ** np.arange(61)}, months)
    bench = pd.Series(100 * 1.005 ** np.arange(61), months)
    per_usd = pd.DataFrame({"A": 1.02 ** np.arange(61), "B": 1.0}, months)
    out = shares.report(levels, bench, per_usd, pd.Series([0.0], months[:1] - pd.Timedelta(days=1)).reindex(months, method="ffill"), True, ["A", "B"])
    a = out["markets"]["A"]
    assert out["end"] == out["currency_end"] == "2025-12-31" and [w["id"] for w in out["windows"]] == ["three", "five", "all"]
    assert a["performance"]["year"] == pytest.approx((1.01 ** 12 - 1) * 100, abs=0.05) and a["performance"] == a["dollar"]
    assert a["excess"]["year"] == pytest.approx((1.01 ** 12 - 1.005 ** 12) * 100, abs=0.05)
    assert a["local"]["year"] == pytest.approx((1.0302 ** 12 - 1) * 100, abs=0.05)                     # 1.01 x 1.02
    assert a["fx_effect"]["year"] == pytest.approx((1.01 ** 12 - 1.0302 ** 12) * 100, abs=0.05) and out["markets"]["B"]["fx_effect"]["year"] == 0
    assert "excess" not in out["markets"]["benchmark"]
    five = next(w for w in out["windows"] if w["id"] == "five")
    assert five["returns"] == 60 and five["growth"]["A"][-1] == pytest.approx(100 * 1.01 ** 60, abs=0.05) and set(five["drawdown"]["A"]) == {0}
    assert out["rolling"]["size"] == 24 and len(out["rolling"]["dates"]) == 37 and set(out["rolling"]["pairs"]) == {"A-B"}


def test_a_market_without_a_full_history_gets_no_risk_figures_for_that_time():
    months = pd.date_range("2020-12-31", periods=61, freq="ME")
    rng = np.random.default_rng(4)
    path = lambda: 100 * np.cumprod(1 + rng.normal(0.005, 0.04, 61))
    out = shares.windows(months[0], months[-1], True)
    assert [w["start"] for w in out] == [pd.Timestamp("2022-12-31"), months[0], months[0]] and out[-1]["label"] == "Since January 2021"
    levels = pd.DataFrame({"A": path(), "B": path()}, months)
    report = shares.report(levels, pd.Series(path(), months), pd.DataFrame(), pd.Series(2.0, months), True, ["A"])
    r = report["markets"]["B"]["risk"]
    assert r["three"]["var"] is None and r["five"]["var"] is not None                                # 36 months are too few for a tail
    assert report["markets"]["A"]["local"] is None and report["currency_end"] is None                 # no exchange rates stored
    assert report["windows"][0]["correlation"]["average"] is None                                    # only one market on the list


def test_equity_settings_are_checked():
    raw = lambda: yaml.safe_load((config.ROOT / "config" / "equity.yaml").read_text(encoding="utf-8"))
    codes, lists = {c.iso3 for c in config.countries()}, set(config.classifications())
    config.parse_equity(raw(), codes, lists)
    for change, message in ((lambda r: r["markets"].update(BRA="NONE"), "no such fund"), (lambda r: r["markets"].update(KOR="EWT"), "not in countries.yaml: KOR"),
                            (lambda r: r["benchmarks"].pop("msci"), "one fund for each list")):
        broken = raw()
        change(broken)
        with pytest.raises(ValueError, match=message):
            config.parse_equity(broken, codes, lists)
    with pytest.raises(ValueError, match="TW is already"):
        config.parse_places({"TW": ["TWN", "Taiwan"]}, config.countries())


# ---- through the API -------------------------------------------------------------------------

@pytest.fixture(scope="module")
def client(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    mp.setenv("DATA_DIR", str(tmp_path_factory.mktemp("data")))
    store.save([(SOURCE, build(pd.Timestamp.today().normalize()), [])])
    yield TestClient(main.app, base_url="http://127.0.0.1")
    mp.undo()


def without(*series) -> service.Service:
    obs = build(TODAY)
    return service.Service(obs[~obs["series"].isin(series)].assign(retrieved_at=TODAY), LOG, TODAY)


def test_equity_page_follows_the_chosen_list(client):
    ftse, msci = (client.get(f"/api/equity{q}").json() for q in ("", "?classification=msci"))
    assert ftse["state"] == "ok" and ftse["demo"] and len(ftse["markets"]) == len(config.countries()) and ftse["missing"] == []
    assert (ftse["benchmark"]["ticker"], msci["benchmark"]["ticker"]) == ("VWO", "IEMG")
    assert [m["included"] for m in ftse["markets"] if m["iso3"] == "POL"] == [False] and [m["included"] for m in msci["markets"] if m["iso3"] == "POL"] == [True]
    own = {m["iso3"]: m for m in ftse["markets"]}["BRA"]
    assert own["performance"]["year"] - ftse["benchmark"]["performance"]["year"] == pytest.approx(own["excess"]["year"], abs=0.11)
    assert own["risk"]["five"]["cvar"] >= own["risk"]["five"]["var"] and own["proxy"]["ticker"] == "EWZ"
    assert "TSMC is 21% of the fund used here, but 44% of the stock exchange" in ftse["limited"] and without("tsmc_share").equity()["limited"] is None
    page = client.get("/api/countries/BRA").json()["shares"]
    assert page["performance"] == own["performance"] and page["window"]["id"] == "five"


def test_without_fund_returns_the_page_says_so_and_the_score_does_not_change():
    s, full = without("fund_return"), without()
    assert s.equity() == {"state": "empty", "errors": []} and s.country("BRA")["shares"] is None
    assert [c["score"] for c in s.overview()["countries"]] == [c["score"] for c in full.overview()["countries"]]
    mix = s.mix("own", {"BRA": 10.0}, 100)
    assert s.portfolio(mix)["volatility"] is None
    impacts = {t["id"]: t["impact"] for t in s.scenarios(mix)["scenarios"]}
    assert all(impacts[k] is None for k in ("equity", "taiwan", "early2020", "china2021")) and impacts["usd"] is not None


def test_daily_indexes_are_only_for_the_owner(client, monkeypatch):
    path = "/api/equity/daily"
    assert client.get(path).status_code == 403
    monkeypatch.setattr(main.LIVE, "key", lambda: None)
    assert client.get(path, headers=HEADER).json()["state"] == "off"
    monkeypatch.setattr(main.LIVE, "key", lambda: "secret")
    r = client.get(path, headers=HEADER)
    assert r.json()["state"] == "demo" and r.headers["cache-control"] == "no-store"
    monkeypatch.setattr(main, "PUBLIC_HOST", "risk.example.org")
    monkeypatch.setattr(main.LIVE, "key", lambda: pytest.fail("A public copy must not use the owner's key"))
    assert client.get(path, headers=HEADER).json()["state"] == "off"


def test_overview_requests_only_recent_indexes_and_matches_the_daily_view(client, monkeypatch):
    starts = []
    def fetch(http, key, names, start):
        starts.append(date.fromisoformat(start))
        days = pd.bdate_range(start=start, end=date.today())
        levels = pd.Series(100.0, index=days)
        levels.iloc[-1] = 98.0
        return {code: levels for code in names}, []

    monkeypatch.setattr(main.LIVE, "key", lambda: "test")
    monkeypatch.setattr(main.LIVE, "fetch_indexes", fetch)
    monkeypatch.setattr(service.Service, "is_demo", lambda self: False)
    path = "/api/equity/daily"
    assert client.get(path + "?brief=true").status_code == 403
    short = client.get(path + "?brief=true", headers=HEADER)
    brief, full = short.json(), client.get(path, headers=HEADER).json()
    assert (date.today() - starts[0]).days == 31 and (date.today() - starts[1]).days > 1800
    assert short.headers["cache-control"] == "no-store" and "windows" not in brief
    assert brief["share_mover"] == full["share_mover"] and brief["end"] == full["end"]
    assert brief["markets"] == [{"iso3": m["iso3"], "performance": {"day": -2.0}} for m in full["markets"]]


def test_daily_indexes_are_worked_out_and_not_kept():
    s, days = without(), pd.bdate_range(end=TODAY - pd.Timedelta(days=2), periods=5 * 262)
    rng = np.random.default_rng(5)
    index = lambda: pd.Series(1000 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, len(days)))), days)
    settings = config.equity()["daily"]
    out = s.daily_equity({settings["benchmark"]["id"]: index(), settings["markets"]["BRA"]: index(), settings["markets"]["TWN"]: index()}, ["one is missing"])
    assert out["state"] == "ok" and not out["monthly"] and {m["iso3"] for m in out["markets"]} == {"BRA", "TWN"} and out["errors"] == ["one is missing"]
    assert "day" in out["horizons"] and "Saudi Arabia" in out["missing"] and out["windows"][0]["id"] == "year"
    assert s.equity()["monthly"] and s.daily_equity({}, []) == {"state": "failed", "errors": ["No index values were returned"]}


def test_daily_moves_survive_a_gap_between_currency_and_share_dates():
    days = pd.bdate_range("2026-12-16", periods=2)
    levels = pd.DataFrame({"BRA": [100, 97]}, index=days)
    past = pd.DatetimeIndex(["2026-12-10"])
    out = shares.report(levels, pd.Series([100, 102], index=days),
                        pd.DataFrame({"BRA": [5]}, index=past), pd.Series([4], index=past), False, ["BRA"])
    assert out["markets"]["BRA"]["performance"]["day"] == -3
    assert out["currency_end"] is None and out["markets"]["BRA"]["local"] is None


def test_disclosed_shares_through_the_api(client):
    body = client.post("/api/portfolio", json={"mode": "calpers"}).json()
    assert body["mode"] == "calpers" and body["whole"] == "all public equity" and body["fund_bn"] == 225.68
    assert body["basis"]["status"] == "Actual holdings, published by CalPERS" and body["basis"]["as_of"] == "2025-06-30"
    assert body["total"] == pytest.approx(20263.7 / 225676.2 * 100, abs=0.01)
    for part in ("risk_share", "score_money", "volatility_share", "volatility_money"):
        assert sum(c[part] for c in body["countries"]) == pytest.approx(1, abs=0.002), part
    o, v = body["others"], body["volatility"]
    assert o["names"] and not set(o["names"]) & {c["name"] for c in body["countries"]} and not o["unplaced"] and body["scored_share"] + o["share"] == pytest.approx(1, abs=0.001) == v["covered"] + o["share"]
    assert body["held"] == len(body["countries"]) + len(o["names"]) and v["value"] < v["undiversified"]
    # Value at risk in dollars is for the shares that have a fund, not for everything CalPERS owns.
    assert v["var"]["usd_m"] == pytest.approx(-v["var"]["loss"] / 100 * v["covered"] * 20263.7, rel=0.02)
    # The other list of emerging markets changes ranks, not what CalPERS holds.
    other = client.post("/api/portfolio?classification=msci", json={"mode": "calpers"}).json()
    assert [c["weight"] for c in other["countries"]] == [c["weight"] for c in body["countries"]] and "Poland" not in [c["name"] for c in body["countries"]]


def test_research_page_agrees_with_itself(client):
    body, mix = client.get("/api/calpers").json(), client.post("/api/portfolio", json={"mode": "calpers"}).json()
    assert body["text"].endswith(mix["text"]) and f"{body['share']:.1f}% of its public equity" in body["text"]
    for part in ("countries", "sectors"):
        assert sum(r["share"] for r in body[part]) == pytest.approx(100, abs=0.1), part
        assert sum(r["fund"] or 0 for r in body[part]) == pytest.approx(100, abs=0.1), part
        assert sum(r["value"] for r in body[part]) == pytest.approx(body["value"], abs=1), part
    assert len(body["largest"]) == 10 and body["top"] == pytest.approx(sum(r["share"] for r in body["largest"]), abs=0.05)
    assert sum(q["securities"] for q in body["quality"]) == body["list"]["securities"] > body["securities"] > body["companies"]
    worst = min(client.post("/api/scenarios", json={"mode": "calpers"}).json()["scenarios"], key=lambda s: s["impact"])
    assert f"“{worst['name']}”" in next(r["text"] for r in body["sources_of_risk"] if r["label"] == "Largest loss in the stress tests")
    assert sum(r["net"] for r in body["currencies"]["rows"]) == pytest.approx(body["currencies"]["total"]["net"], abs=0.1)
    assert [r["ticker"] for r in body["portfolios"]["funds"]] == ["VWO", "IEMG"] and body["portfolios"]["total"] == 13921.0


def test_holdings_can_be_downloaded_with_the_country_of_each_line(client):
    r = client.get("/api/calpers/holdings.csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert "calpers-holdings-2025-06-30.csv" in r.headers["content-disposition"] and len(rows) == 6047
    assert {"name", "shares", "value", "country", "industry", "match"} <= set(rows[0])


def test_index_fund_is_an_estimate_of_the_published_size(client):
    body = client.post("/api/portfolio", json={"mode": "benchmark"}).json()
    assert body["basis"]["status"] == "Estimate, not CalPERS' holdings" and body["fund_bn"] == 13.92 and body["total"] == 100
    assert body["others"] == {"names": ["Luxembourg"], "unplaced": True, "weight": 12, "share": 0.12} and body["volatility"]["tracking"] is None
    assert client.post("/api/portfolio", json={"mode": "benchmark", "fund_bn": 5}).json()["fund_bn"] == 5
    with pytest.raises(service.NotStored):
        without("fund_weight").mix("benchmark")
    assert without("fund_weight").portfolio(without("fund_weight").mix("own", {"BRA": 1.0}))["volatility"]["tracking"] is None


def test_only_the_newest_report_of_the_index_fund_counts():
    """A country that leaves the fund keeps its last row in the store, so the weights must not add up to more than 100%."""
    obs = build(TODAY)
    old = obs[(obs["series"] == "fund_weight") & (obs["country"] == "LUX")].assign(country="KWT", obs_date=pd.Timestamp("2026-06-30"))
    s = service.Service(pd.concat([obs, old]).assign(retrieved_at=TODAY), LOG, TODAY)
    assert s.mix("benchmark").weights.sum() == pytest.approx(100)


def test_shares_are_not_tested_as_bonds(client):
    for mode in ("calpers", "benchmark"):
        body = client.post("/api/scenarios", json={"mode": mode}).json()
        assert [s["id"] for s in body["scenarios"]] == ["equity", "taiwan", "early2020", "china2021", "usd", "fx", "fuel"]
        assert body["skipped"] == ["Rising global interest rates", "Sovereign credit deterioration"]
        for s in body["scenarios"]:
            assert sum(c["contribution"] for c in s["countries"]) == pytest.approx(s["impact"], abs=0.06) and s["estimated_share"] < 1
    # The falling market itself has a slope of exactly one.
    taiwan = next(c for c in body["scenarios"][1]["countries"] if c["iso3"] == "TWN")
    assert (taiwan["driver"], taiwan["impact"], taiwan["low"], taiwan["high"], taiwan["months"]) == (1, -30, -30, -30, 60)


def test_a_replay_uses_the_months_in_the_settings():
    s = without()
    levels = s.share_levels()
    test = next(t for t in s.scenarios(s.mix("own", {"BRA": 100.0}))["scenarios"] if t["id"] == "early2020")
    assert test["impact"] == pytest.approx((levels["BRA"]["2020-03-31"] / levels["BRA"]["2019-12-31"] - 1) * 100, abs=0.01) and not test["has_range"]


@pytest.mark.parametrize("bad", [{"mode": "pension"}, {"mode": "own"}, {"mode": "calpers", "weights": "x"}, {"mode": "benchmark", "fund_bn": 0}])
def test_bad_requests_are_refused(client, bad):
    for path in ("/api/portfolio", "/api/scenarios"):
        assert client.post(path, json=bad).status_code == 422


def test_one_market_has_its_own_volatility_and_all_of_the_risk(client):
    body = client.get("/api/portfolio?holdings=BRA:10&fund_bn=50").json()
    own = client.get("/api/equity").json()
    risk = next(m for m in own["markets"] if m["iso3"] == "BRA")["risk"]["five"]
    v = body["volatility"]
    assert (v["value"], v["var"]["loss"], v["cvar"]["loss"], v["beta"]) == (risk["volatility"], risk["var"], risk["cvar"], risk["beta"])
    assert v["undiversified"] == v["value"] and body["countries"][0]["volatility_share"] == 1
    assert v["var"]["usd_m"] == pytest.approx(-risk["var"] / 100 * 5000, abs=3)                       # 10% of $50 billion


def test_an_address_never_shows_up_in_an_error():
    with pytest.raises(FetchError) as e:
        Http(None, transport=httpx.MockTransport(lambda r: httpx.Response(404)), sleep=lambda s: None, min_interval=0).get_bytes("https://x.test/a?api_key=secret", until=b"z")
    assert "secret" not in str(e.value)


def test_the_separate_check_agrees_and_notices_a_wrong_number():
    """verify.py works the same measures out in plain Python, without using equity.py."""
    s = without()
    rows = s.obs[(s.obs["series"] == "fund_return") & (s.obs["country"] == "BRA")].sort_values("obs_date").tail(3)
    filed = {d.date(): v for d, v in zip(rows["obs_date"], rows["value"])}
    checked, problems = verify.compare_shares(s, {"BRA": filed})
    assert problems == [] and checked == 3 + 7 * (len(config.countries()) + 1) + 1
    filed[max(filed)] += 0.01
    s.equity()["markets"][0]["risk"]["five"]["beta"] += 0.02
    assert len(verify.compare_shares(s, {"BRA": filed})[1]) == 2


def test_measures_do_not_depend_on_the_size_of_the_holdings():
    returns = pd.DataFrame(np.random.default_rng(6).normal(0, 0.04, (60, 2)), columns=["A", "B"])
    small, large = (equity.portfolio_risk(pd.Series({"A": 1.0, "B": 3.0}) * k, returns, 12) for k in (1, 25))
    assert small["volatility"] == pytest.approx(large["volatility"]) and small["parts"] == pytest.approx(large["parts"])
