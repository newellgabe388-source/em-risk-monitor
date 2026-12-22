"""FRED: live only. Its terms forbid storing the data, so these tests also check that nothing is kept."""
import json
import logging

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import derive, main, service, store
from app.http import FetchError, Http
from app.providers import PROVIDERS, fred
from tests.synthetic import SOURCE, build

KEY = "k" * 32
HEADERS = {"X-Requested-By": "em-risk-monitor"}


def reply(values):
    return json.dumps({"observations": [{"date": d, "value": v} for d, v in values]})


def client(handler):
    return Http(None, transport=httpx.MockTransport(handler), sleep=lambda s: None, min_interval=0, retries=1)


def test_parse_skips_missing_values_and_rejects_other_formats():
    s = fred.parse(reply([("2026-01-02", "4.10"), ("2026-01-01", "."), ("2025-12-31", "4.00")]))
    assert s.tolist() == [4.0, 4.1] and s.index[-1] == pd.Timestamp("2026-01-02")
    for bad in ("<html>", "{}", "[]", reply([("2026-01-01", ".")])):
        with pytest.raises(FetchError):
            fred.parse(bad)


def test_changes_compare_with_the_last_value_known_back_then():
    s = pd.Series([2.0, 3.0, 5.0, 4.0], pd.to_datetime(["2024-01-01", "2024-06-01", "2025-06-10", "2026-06-10"]))
    c = derive.conditions(s, percent=False)
    # A year before 2025-06-10 the last value was 3, so +2. A year before 2026-06-10 it was 5, so -1.
    assert (c["value"], c["change_12m"], c["largest_rise"]["value"]) == (4, -1, 2)
    assert c["largest_rise"]["date"] == pd.Timestamp("2025-06-10")
    assert derive.conditions(s, percent=True)["change_12m"] == pytest.approx(-20)
    short = derive.conditions(s.iloc[:1], percent=False)
    assert short["change_12m"] is None and short["largest_rise"] is None


def test_a_rejected_key_is_explained_and_never_repeated_in_the_message(caplog):
    caplog.set_level(logging.INFO)
    calls = []
    data, errors = fred.fetch(client(lambda r: calls.append(r) or httpx.Response(400)), KEY)
    assert not data and len(calls) == 1 and "did not accept the key" in errors[0]
    assert KEY in str(calls[0].url) and KEY not in str(errors) + caplog.text


def test_one_failed_series_leaves_the_others_and_no_connection_stops_early():
    def one_down(r):
        return httpx.Response(500) if "DGS10" in str(r.url) else httpx.Response(200, text=reply([("2026-01-02", "1")]))
    data, errors = fred.fetch(client(one_down), KEY)
    assert set(data) == set(fred.SERIES) - {"DGS10"} and len(errors) == 1 and KEY not in errors[0]

    calls = []
    def offline(r):
        calls.append(1)
        raise httpx.ConnectError(f"no route to {r.url}")
    data, errors = fred.fetch(client(offline), KEY)
    assert not data and len(calls) == 2 and KEY not in str(errors)


def test_fred_is_not_part_of_the_stored_refresh():
    assert fred not in PROVIDERS


def test_endpoint_is_live_and_leaves_nothing_on_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    store.save([(SOURCE, build(pd.Timestamp.today().normalize()), [])])
    app = TestClient(main.app, base_url="http://127.0.0.1")
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    assert app.get("/api/global").status_code == 403
    assert app.get("/api/global", headers=HEADERS).json()["state"] == "off"
    monkeypatch.setenv("FRED_API_KEY", KEY)
    assert app.get("/api/global", headers=HEADERS).json()["state"] == "demo"

    monkeypatch.setattr(service.Service, "is_demo", lambda self: False)
    today, asked = pd.Timestamp.today().normalize(), []
    values = [((today - pd.Timedelta(days=d)).date().isoformat(), str(v)) for d, v in ((400, 77.125), (100, 80), (0, 98.765))]
    monkeypatch.setattr(main, "Http", lambda **kw: client(lambda r: asked.append(1) or httpx.Response(200, text=reply(values))))
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    for _ in range(2):
        r = app.get("/api/global", headers=HEADERS)
    body = r.json()
    assert body["state"] == "ok" and len(asked) == 2 * len(fred.SERIES) and r.headers["cache-control"] == "no-store"
    oil = next(s for s in body["series"] if s["kind"] == "percent")
    assert oil["value"] == 98.77 and oil["change_3m"] == 23.46       # 98.765 / 80 - 1
    assert KEY not in r.text
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    assert "FRED" not in app.get("/api/countries/BRA/briefing").text   # the AI facts never include it
