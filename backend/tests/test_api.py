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
    yield TestClient(app)
    mp.undo()


def test_no_data_is_a_clear_503(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    r = TestClient(app).get("/api/overview")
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
