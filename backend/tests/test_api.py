"""End-to-end through the API, on synthetic data."""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import service, store
from app.config import countries, scheme
from app.main import app
from tests.synthetic import SOURCE, build


EMERGING = [c.iso3 for c in countries() if scheme().emerging(c.iso3)]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    mp.setenv("DATA_DIR", str(tmp_path_factory.mktemp("data")))
    store.save([(SOURCE, build(pd.Timestamp.today().normalize()), [])])
    yield TestClient(app, base_url="http://127.0.0.1")
    mp.undo()


def test_no_data_is_a_clear_503(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    r = TestClient(app, base_url="http://127.0.0.1").get("/api/overview")
    assert r.status_code == 503 and "refresh" in r.json()["detail"]


def test_overview(client):
    body = client.get("/api/overview").json()
    assert body["demo"] is True and len(body["countries"]) == len(countries())
    # Ranked markets first, in order. The rest follow without a rank.
    ranks = [c["rank"] for c in body["countries"]]
    assert ranks == [*range(1, len(EMERGING) + 1), *[None] * (len(countries()) - len(EMERGING))]
    assert all(len(c["map_label"]) == 4 for c in body["countries"])


def test_overview_summary_fields_agree_with_the_scores(client):
    body = client.get("/api/overview").json()
    rows, monitor = [c for c in body["countries"] if c["included"]], body["monitor"]
    assert body["summary"]["title"].startswith(f"{rows[0]['name']} has the highest risk score")
    assert monitor["average"] == pytest.approx(sum(c["score"] for c in rows) / len(EMERGING), abs=0.06)
    assert monitor["average_year_ago"] == pytest.approx(sum(c["score_year_ago"] for c in rows) / len(EMERGING), abs=0.06)
    assert monitor["average_change_12m"] == pytest.approx(monitor["average"] - monitor["average_year_ago"], abs=0.11)
    assert [b["label"] for b in body["bands"]] == ["Lower", "Moderate", "Elevated", "High"]
    for f in body["factors"]:
        scores = [c["categories"][f["id"]] for c in rows if c["categories"][f["id"]] is not None]
        assert f["average"] == pytest.approx(sum(scores) / len(scores), abs=0.06)
        assert f["covers"] and f["short"]
    for c in rows:
        highest = max(v for v in c["categories"].values() if v is not None)
        assert c["pressure"]["score"] == highest and c["headline"] is None
        assert "score_note" in c
        # The named driver moved the score in the direction it went.
        assert c["driver"] is None or (c["driver"]["delta"] > 0) == (c["change_12m"] > 0)
    noted = [c for c in body["countries"] if c["score_note"]]
    assert noted and all(c["score_note"] for c in noted)
    assert body["monitor"]["equity_end"]


def test_page_texts_quote_the_numbers_beside_them(client):
    country = client.get("/api/countries/BRA").json()
    assert f"scores {country['summary']['score']:.1f} out of 100" in country["text"]
    mix = client.get("/api/portfolio?holdings=BRA:5,IND:5").json()
    assert f"scores {mix['score']:.1f} out of 100" in mix["text"]
    assert mix["band"] == next(b["label"] for b in country["bands"] if mix["score"] < b["max"])
    # Equal weights: the riskier market comes first.
    assert mix["countries"][0]["score"] >= mix["countries"][1]["score"]
    tests = client.get("/api/scenarios?holdings=BRA:5,IND:5").json()
    worst = min(tests["scenarios"], key=lambda s: s["impact"])
    assert f"“{worst['name']}”: {-worst['impact']:.2f}% of the whole fund" in tests["text"]


def test_country_numbers_reconcile(client):
    body = client.get("/api/countries/BRA").json()
    items = [i for c in body["categories"] for i in c["indicators"]]
    assert sum(c["effective_weight"] for c in body["categories"]) == pytest.approx(1)
    assert sum(c["contribution"] for c in body["categories"]) == pytest.approx(body["summary"]["score"], abs=0.3)
    assert sum(i["contribution"] for i in items) == pytest.approx(body["summary"]["score"], abs=0.15)
    drivers = sum(i["contribution"] - i["contribution_year_ago"] for i in items)
    assert drivers == pytest.approx(body["summary"]["change_12m"], abs=0.2)
    assert next(i for i in items if i["id"] == "equity_vol")["status"] == "not_connected"
    assert body["history"][-1]["score"] == body["summary"]["score"]


def test_projections_are_returned_but_never_scored(client):
    points = client.get("/api/series/gdp_growth?countries=BRA").json()["series"]["BRA"]
    assert points[-1]["projection"] is True
    items = client.get("/api/countries/BRA").json()["categories"][0]["indicators"]
    assert items[0]["obs_date"] == points[-2]["date"]


def test_stale_values_are_shown_but_not_scored():
    today = pd.Timestamp("2026-12-01")
    obs = build(today)
    keep = ~((obs["series"] == "fx_usd") & (obs["country"] == "BRA") & (obs["obs_date"] > "2026-08-01"))
    log = pd.DataFrame(columns=["run_at", "source", "status", "rows", "errors"])
    s = service.Service(obs[keep].assign(retrieved_at=today), log, today)
    market = next(c for c in s.country("BRA")["categories"] if c["id"] == "market")
    vol = market["indicators"][0]
    assert vol["status"] == "stale" and vol["value"] is not None and vol["score"] is None
    assert market["score"] is None
    assert market["effective_weight"] == market["contribution"] == 0
    # With no usable currency data, the 20% macro factor has 20 / 80 = 25% of the weight.
    macro = next(c for c in s.country("BRA")["categories"] if c["id"] == "macro")
    assert macro["effective_weight"] == 0.25
    unscored = s.country("BRA", {"market": 1})
    assert unscored["summary"]["score"] is None
    assert next(c for c in s.overview({"market": 1})["countries"] if c["iso3"] == "BRA")["main_factor"] is None
    assert all(c["effective_weight"] is None and c["contribution"] is None for c in unscored["categories"])


def test_factor_points_use_effective_weights_before_rounding():
    today = pd.Timestamp("2026-12-01")
    log = pd.DataFrame(columns=["run_at", "source", "status", "rows", "errors"])
    s = service.Service(build(today).assign(retrieved_at=today), log, today)
    # Equal scores within each factor. Macro has 75% weight, debt has 25%, the rest have none.
    for i, ind in enumerate(s.model.indicators):
        if ind.category in {"macro", "sovereign"}:
            s.panel.norm[:, s.now, i] = 40 if ind.category == "macro" else 60
    custom = {"macro": 3, "sovereign": 1}
    result = s.country("BRA", custom)
    factors = {c["id"]: (c["effective_weight"], c["contribution"]) for c in result["categories"]}
    assert factors["macro"] == (0.75, 30.0)
    assert factors["sovereign"] == (0.25, 15.0)
    assert factors["market"] == (0.0, 0.0)
    assert result["summary"]["score"] == 45
    overview = s.overview(custom)
    assert overview["monitor"]["average_band"] == "Elevated"
    # Despite sovereign credit's higher factor score, the largest contribution is macro.
    assert all(c["main_factor"]["contribution"] == 30.0 and c["main_factor"]["name"] == "Macroeconomic"
               for c in overview["countries"])
    assert "30.0 points from growth, inflation and jobs" in result["text"]


def test_expired_data_is_not_reported_as_a_market_wide_change():
    today = pd.Timestamp("2026-12-01")
    obs = build(today)
    gone = (obs["series"] == "interest_burden") & (obs["country"] == "IND") & (obs["obs_date"] > "2022-12-31")
    log = pd.DataFrame(columns=["run_at", "source", "status", "rows", "errors"])
    s = service.Service(obs[~gone].assign(retrieved_at=today), log, today)
    assert next(c for c in s.overview()["countries"] if c["iso3"] == "IND")["coverage_changed"]
    assert "IND" not in {m["iso3"] for m in s.overview()["movers"]}
    assert any(m["indicator"] == "interest_burden" and m["value"] is None for m in s.country("IND")["movers"])


def test_custom_weights(client):
    only = client.get("/api/overview?weights=political:1").json()
    # Political data covers 70% of that category, so the country score equals its category score.
    assert only["custom_weights"] and all(c["score"] == c["categories"]["political"] for c in only["countries"])
    for bad in ("nope:1", "macro:x", "macro:0", "macro:nan", "macro:-1", "macro:1,macro:2"):
        assert client.get(f"/api/overview?weights={bad}").status_code == 422


def test_compare(client):
    body = client.get("/api/compare?countries=BRA,TUR").json()
    assert set(body["history"]) == {"BRA", "TUR"}
    assert next(p for p in body["correlation"]["pairs"] if p["a"] == p["b"])["value"] == 1
    assert client.get("/api/compare?countries=BRA").status_code == 422
    assert client.get("/api/compare?countries=BRA,XXX").status_code == 404
    assert client.get("/api/nothing").status_code == 404


def test_portfolio(client):
    body = client.get("/api/portfolio?holdings=BRA:10,IND:30").json()
    assert (body["total"], body["rest"]) == (40, 60) and body["hhi"] == 0.625
    assert sum(c["contribution"] for c in body["countries"]) == pytest.approx(body["score"], abs=0.06)
    assert sum(r["share"] for r in body["regions"]) == pytest.approx(1)
    alone = client.get("/api/portfolio?holdings=BRA:5").json()
    assert alone["score"] == client.get("/api/countries/BRA").json()["summary"]["score"]


def test_portfolio_follows_custom_category_weights_but_scenarios_do_not(client):
    base, custom = (client.get(f"/api/portfolio?holdings=BRA:50,TUR:50{w}").json() for w in ("", "&weights=monetary:1"))
    assert base["score"] != custom["score"]
    a, b = (client.get(f"/api/scenarios?holdings=BRA:50{w}").json() for w in ("", "&weights=monetary:1"))
    assert a == b


def test_scenarios(client):
    body = client.get("/api/scenarios?holdings=BRA:10,SAU:10").json()
    assert [s["id"] for s in body["scenarios"]] == ["usd", "rates", "fx", "fuel", "sovereign", "equity", "taiwan", "early2020", "china2021"]
    assert body["skipped"] == [] and body["whole"] == "the whole fund"
    for s in body["scenarios"]:
        assert sum(c["contribution"] for c in s["countries"]) == pytest.approx(s["impact"], abs=0.02)
        assert s["low"] <= s["impact"] <= s["high"]
    none = client.get("/api/scenarios?holdings=BRA:10&changes=usd.shock:0").json()["scenarios"]
    assert none[0]["impact"] == 0 and none[1]["impact"] == client.get(
        "/api/scenarios?holdings=BRA:10").json()["scenarios"][1]["impact"]


@pytest.mark.parametrize("query", ["", "?holdings=", "?holdings=BRA:0", "?holdings=XXX:5", "?holdings=BRA:60,IND:60",
                                   "?holdings=BRA:-5", "?holdings=BRA:inf", "?holdings=BRA:1,BRA:2",
                                   "?holdings=BRA:5&changes=usd.shock:999", "?holdings=BRA:5&changes=usd.nope:1"])
def test_bad_portfolio_input_is_refused(client, query):
    assert client.get(f"/api/scenarios{query}").status_code == 422


def test_facts_and_page_report_the_same_change(client):
    for c in client.get("/api/overview").json()["countries"]:
        text = client.get(f"/api/countries/{c['iso3']}/briefing").json()["facts"][0]["text"]
        d = c["change_12m"]
        assert ("also" if d == 0 else f"{'rose' if d > 0 else 'fell'} by {abs(d):.1f} points") in text


def test_facts_match_the_country_page(client):
    detail, body = client.get("/api/countries/BRA").json(), client.get("/api/countries/BRA/briefing").json()
    assert f"{detail['summary']['score']:.1f} out of 100" in body["facts"][0]["text"]
    assert [f["id"] for f in body["facts"]] == [f"F{n + 1}" for n in range(len(body["facts"]))]
    scored = [i for c in detail["categories"] for i in c["indicators"] if i["score"] is not None]
    assert sum(f["kind"] == "indicator" for f in body["facts"]) == len(scored)
    assert all(f["date"] and f["source"] for f in body["facts"] if f["kind"] == "indicator")
    assert body["briefing"] is None


def test_briefings_cannot_be_triggered_by_another_site_or_on_demo_data(client):
    assert client.post("/api/countries/BRA/briefing").status_code == 403
    assert client.post("/api/countries/BRA/briefing", headers={"X-Requested-By": "em-risk-monitor"}).status_code == 409


def test_csv_has_every_indicator_with_its_source(client):
    r = client.get("/api/countries/bra/data.csv")
    lines = r.text.strip().splitlines()
    detail = client.get("/api/countries/BRA").json()
    assert "BRA-" in r.headers["content-disposition"]
    assert len(lines) == 1 + sum(len(c["indicators"]) for c in detail["categories"])
    assert "source_series" in lines[0] and client.get("/api/countries/XXX/data.csv").status_code == 404


def test_monitor_keeps_ecb_out_of_scores_and_monthly_history(client):
    o = client.get("/api/overview").json()
    assert o["monitor"]["scored"] == len(EMERGING)
    assert len(o["monitor"]["trend"]) == len(o["monitor"]["trend_dates"]) == 13
    assert next(c for c in o["countries"] if c["iso3"] == "SAU")["fx_moves"]["5"] is None
    detail = client.get("/api/countries/BRA").json()
    assert all(pd.Timestamp(r["date"]).is_month_end for r in detail["history"][:-1])
    assert "ecb_fx_usd" not in {i["id"] for c in detail["categories"] for i in c["indicators"]}


def test_private_request_bodies_and_coverage(client):
    payload = {"holdings": "BRA:1,SAU:3", "fund_bn": 100}
    body = client.post("/api/portfolio", json=payload).json()
    assert body["fx"]["covered_share"] == 0.25 and body["fx"]["covered_weight"] == 1
    assert body["fx"]["bps"] == body["countries"][1]["fx_effect"]["bps"]
    scenario = client.post("/api/scenarios", json={**payload, "changes": "usd.shock:0"}).json()["scenarios"][0]
    assert scenario["bps"] == scenario["usd_m"] == 0
    for url in ("/api/portfolio", "/api/scenarios"):
        for bad in ({"fund_bn": -1}, {"fund_bn": "NaN"}, {"holdings": "BRA:110"}, {"holdings": "AAA:5"}):
            assert client.post(url, json=payload | bad).status_code == 422
        assert client.post(url, json=payload).headers["cache-control"] == "no-store"


def test_revision_only_changes_after_a_write(client):
    before = client.get("/api/health").json()
    assert before["revision"] and client.get("/api/health").json() == before
    store.save([("ECB", pd.DataFrame(), ["internal failure"])])
    assert client.get("/api/health").json()["revision"] != before["revision"]


def test_public_host_and_paid_endpoints(client, monkeypatch):
    from app import main
    for invalid in ("*", "*.example.test", "https://example.org", "a.test:9000", "a.test,b.test"):
        with pytest.raises(ValueError):
            main.public_hostname(invalid)
    monkeypatch.setattr(main, "PUBLIC_HOST", main.public_hostname("risk.example.org"))
    def unexpected(*args):
        pytest.fail("Public demo must not use local credentials or cached briefings")
    monkeypatch.setattr(main.assistant, "make_client", unexpected)
    monkeypatch.setattr(main.assistant, "saved", unexpected)
    monkeypatch.setattr(main.LIVE, "key", unexpected)
    headers = {"X-Requested-By": "em-risk-monitor"}
    path = "/api/countries/BRA/briefing"
    assert client.get(path).json()["ai"]["available"] is False
    assert client.post(path, headers=headers).status_code == 403
    assert client.get("/api/global", headers=headers).json()["state"] == "off"
    assert all(s["errors"] is None for s in client.get("/api/overview").json()["sources"])


def test_short_horizon_drivers_have_the_correct_prior_dates(client):
    detail = client.get("/api/countries/BRA").json()
    before = pd.Timestamp(detail["month_ago"])
    assert (pd.Timestamp(detail["as_of"]) - before).days == 30
    assert all(pd.Timestamp(m["obs_date_before"]) <= before for m in detail["month_movers"])
    # Only changes of at least .05 points are shown. Small omitted contributions can add up.
    assert sum(m["delta"] for m in detail["month_movers"]) == pytest.approx(
        detail["summary"]["change_30d"], abs=0.4)


def test_ecb_refresh_alone_cannot_make_scores_fresh():
    today = pd.Timestamp("2026-12-20")
    log = pd.DataFrame([{"run_at": today, "source": "ECB", "status": "ok", "rows": 1, "errors": ""}])
    s = service.Service(build(today).assign(retrieved_at=today), log, today)
    assert s.last_refresh() == {"date": None, "days": None}
    assert not s.sources()[0]["affects_scores"]
