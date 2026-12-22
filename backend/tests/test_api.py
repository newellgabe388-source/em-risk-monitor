"""End-to-end through the API, on synthetic data."""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import service, store
from app.main import app
from tests.synthetic import SOURCE, build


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
    assert body["demo"] is True and len(body["countries"]) == 10
    assert [c["rank"] for c in body["countries"]] == sorted(c["rank"] for c in body["countries"])


def test_country_numbers_reconcile(client):
    body = client.get("/api/countries/BRA").json()
    items = [i for c in body["categories"] for i in c["indicators"]]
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
    assert [s["id"] for s in body["scenarios"]] == ["usd", "rates", "fx", "fuel", "sovereign", "equity"]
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
