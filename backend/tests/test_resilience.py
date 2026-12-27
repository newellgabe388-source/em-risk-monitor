"""Phase 4: a second implementation of the maths, missing data, outages, damage and hostile requests."""
import subprocess
import sys
import threading

import httpx
import numpy as np
import pandas as pd
import pytest
import yaml
from fastapi.testclient import TestClient

from app import config, main, refresh, service, store, verify
from app import http as http_module
from app.providers.base import frame
from tests.synthetic import SOURCE, build

TODAY = pd.Timestamp("2026-12-01")
LOG = pd.DataFrame(columns=["run_at", "source", "status", "rows", "errors"])
RAW_NAMES = {"fx_usd": "fx", "cpi_yoy": "cpi", "policy_rate": "policy", "gpr_share": "gpr"}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def offline(monkeypatch):
    original = http_module.Http.__init__

    def broken(self, *args, **kw):
        def fail(request):
            raise httpx.ConnectError("no network")
        original(self, *args, **kw | {"transport": httpx.MockTransport(fail), "sleep": lambda s: None})
    monkeypatch.setattr(http_module.Http, "__init__", broken)


def client():
    return TestClient(main.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


# ---- numbers ---------------------------------------------------------------------------------

@pytest.mark.parametrize("share_missing", [0, 0.2, 0.35, 0.5])
def test_a_second_implementation_gives_the_same_scores(share_missing):
    """verify.py repeats the maths without the engine's code. Remove series at random and both must still agree."""
    obs = build(TODAY, seed=3)
    rng = np.random.default_rng(int(share_missing * 10))
    pairs = obs[["country", "series"]].drop_duplicates()
    gone = pairs[rng.random(len(pairs)) < share_missing]
    obs = obs[~obs.set_index(["country", "series"]).index.isin(gone.set_index(["country", "series"]).index)]
    s = service.Service(obs.assign(retrieved_at=TODAY), LOG, TODAY)
    model = yaml.safe_load((config.ROOT / "config" / "risk_model.yaml").read_text(encoding="utf-8"))
    scored = 0
    for c in s.countries:
        own = obs[(obs["country"] == c.iso3) & ~obs["is_projection"].astype(bool)]
        raw = {RAW_NAMES.get(k, k): dict(zip(g["obs_date"].dt.date, g["value"])) for k, g in own.groupby("series")}
        values = verify.indicators(raw, TODAY.date())
        expected = verify.score(values, model, TODAY.date())
        checked, problems = verify.compare(s.country(c.iso3), values, expected, model, TODAY.date())
        assert problems == []
        scored += expected is not None
    # With nothing missing every country is scored. With half missing, too little is left to score any.
    assert scored == {0: len(s.countries), 0.5: 0}.get(share_missing, scored) and (share_missing != 0.2 or scored > 0)


def test_verify_notices_a_wrong_value_and_a_wrong_score():
    model = {"categories": [{"indicators": [{"id": "x", "max_age_days": 400}]}]}
    page = {"summary": {"score": 50.0}, "categories": [{"indicators": [
        {"id": "x", "name": "X", "value": 1.0, "score": 10.0, "status": "historical", "obs_date": "2025-12-31"}]}]}
    day = pd.Timestamp("2025-12-31").date()
    assert verify.compare(page, {"x": (day, 1.0)}, 50.0, model, TODAY.date()) == (1, [])
    assert len(verify.compare(page, {"x": (day, 1.2)}, 51.0, model, TODAY.date())[1]) == 2


# ---- outages and damage ----------------------------------------------------------------------

def test_first_refresh_without_a_network_shows_no_scores(folder, offline):
    assert refresh.main() == 1
    body = client().get("/api/overview").json()
    assert all(c["score"] is None for c in body["countries"]) and body["refresh"]["date"] is None
    assert {s["status"] for s in body["sources"]} == {"failed"}


def test_an_outage_keeps_the_last_good_scores(folder, offline):
    store.save([(SOURCE, build(pd.Timestamp.today().normalize()), [])])
    before = [c["score"] for c in client().get("/api/overview").json()["countries"]]
    refresh.run()
    after = client().get("/api/overview").json()
    assert [c["score"] for c in after["countries"]] == before and None not in before


def test_scores_are_saved_before_the_slow_news_service_answers(folder, offline, monkeypatch):
    monkeypatch.setattr(refresh.PROVIDERS[0], "fetch", lambda c, h: (frame([{
        "country": "BRA", "series": "unemployment", "obs_date": "2025-12-31", "value": 7}]), []))
    seen = []

    def slow_news():
        seen.append(len(store.load()[0]))
        raise RuntimeError("news is broken")
    monkeypatch.setattr(refresh.headlines, "collect", slow_news)
    results = refresh.run()
    assert seen == [1] and results[-1][2] == ["RuntimeError: news is broken"]   # and a news problem hides no scores


def test_a_damaged_file_says_what_to_do(folder, offline, capsys):
    store.db_path().write_bytes(b"not a database" * 400)
    r = client().get("/api/overview")
    assert r.status_code == 503 and "Delete monitor.duckdb" in r.json()["detail"]
    assert refresh.main() == 1 and "Delete monitor.duckdb" in capsys.readouterr().out
    assert store.db_path().read_bytes().startswith(b"not a database")   # never removed for the user


def test_other_kinds_of_damage_are_recognised(folder):
    store.save([(SOURCE, build(TODAY), [])])
    whole = store.db_path().read_bytes()
    middle = len(whole) // 2
    for broken in (b"", whole[:5000], whole[:20_000] + bytes(middle) + whole[20_000 + middle:]):
        store.db_path().write_bytes(broken)
        with pytest.raises(store.DataFileError, match="damaged"):
            store.load()


def test_a_file_open_elsewhere_is_not_called_damaged(folder):
    """The advice for damage is to delete the file, so it must not be given for a healthy one."""
    store.save([(SOURCE, build(TODAY), [])])
    script = f"import duckdb, sys; c = duckdb.connect({str(store.db_path())!r}); print('open', flush=True); sys.stdin.read()"
    other = subprocess.Popen([sys.executable, "-c", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        other.stdout.readline()
        with pytest.raises(store.DataFileError, match="Close any other program") as e:
            store.load()
        assert "Delete" not in str(e.value)
    finally:
        other.communicate()


def test_refreshes_at_the_same_time_do_not_collide(folder):
    store.save([(SOURCE, build(TODAY), [])])
    rows, errors = len(store.load()[0]), []

    def save():
        try:
            store.save([("IMF", frame([]), ["down"])])
        except Exception as e:
            errors.append(e)
    threads = [threading.Thread(target=save) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    obs, log = store.load()
    assert not errors and len(obs) == rows and len(log) == 6
    assert [p.name for p in folder.iterdir()] == ["monitor.duckdb"]


def test_old_downloads_are_reported(folder):
    log = pd.DataFrame([{"run_at": TODAY - pd.Timedelta(days=30, hours=-12), "source": "IMF", "status": "ok", "rows": 1, "errors": ""},
                        {"run_at": TODAY, "source": "IMF", "status": "failed", "rows": 0, "errors": "x"},
                        {"run_at": TODAY, "source": "GDELT headlines", "status": "ok", "rows": 1, "errors": ""}])
    s = service.Service(build(TODAY).assign(retrieved_at=TODAY), log, TODAY)
    assert s.last_refresh() == {"date": "2026-11-01", "days": 30}


# ---- requests --------------------------------------------------------------------------------

def test_other_host_names_are_refused():
    """Otherwise a website could point its name at this computer and use the app, paid briefings included."""
    assert client().get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert client().get("/api/health", headers={"host": "localhost:8000"}).status_code == 200


def test_pages_carry_a_strict_policy():
    h = client().get("/api/health").headers
    assert "default-src 'self'" in h["content-security-policy"] and "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("path", ["/", "/country/BRA"])
def test_dashboard_pages_are_not_cached(path):
    """A cached homepage would keep asking for page scripts that a rebuild has already replaced."""
    if not (main.DIST / "index.html").exists():
        pytest.skip("dashboard is not built")
    assert client().get(path).headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/%2e%2e/%2e%2e/.env", "/assets/%2e%2e/%2e%2e/.env", "/api/countries/%2e%2e%2f.env"])
def test_files_outside_the_dashboard_are_never_served(path):
    r = client().get(path)
    assert r.status_code == 404 or r.text.lstrip().lower().startswith("<!doctype html>")
