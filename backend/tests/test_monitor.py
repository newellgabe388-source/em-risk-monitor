"""Short-term signals and whole-fund arithmetic checked by hand."""
import asyncio
import io
import zipfile
from datetime import date, datetime, timedelta, timezone

import duckdb
import numpy as np
import pandas as pd
import pytest

from app import main, monitor, portfolio, store, verify
from app.config import countries, equity
from app.providers import bis, ecb, gdelt
from app.providers.base import frame
from app.service import Service
from tests.synthetic import SOURCE, build


def test_largest_move_ignores_flat_and_missing_markets():
    assert monitor.largest_move({}) is None
    assert monitor.largest_move({"IND": -0.0, "SAU": None, "TWN": np.nan, "POL": np.inf}) is None
    assert monitor.largest_move({"TWN": -2, "IND": 1}) == "TWN"
    assert monitor.largest_move({"TWN": -2, "IND": 2, "BRA": None}) == "IND"


def test_daily_movers_use_displayed_returns_and_the_selected_market_list():
    today = pd.Timestamp("2026-12-18")
    log = pd.DataFrame(columns=["run_at", "source", "status", "rows", "errors"])
    s = Service(build(today).assign(retrieved_at=today), log, today)
    # +0.504% and -0.501% both display as 0.50% in magnitude. Poland is outside the FTSE list.
    fx = {"TWN": 0.504, "BRA": -0.501, "POL": 2}
    s.fx["returns"][1] = np.array([fx.get(c.iso3, np.nan) for c in s.countries])
    assert s.overview()["monitor"]["fx_mover"] == "BRA"
    assert s.overview(scheme="msci")["monitor"]["fx_mover"] == "POL"

    # From a starting level of 100, +1.24% and -1.21% tie at 1.2%. The benchmark is never a contender.
    daily = equity()["daily"]
    days = pd.bdate_range(end=s.fx["end"], periods=2)
    levels = {"TWN": 101.24, "IND": 98.79, "POL": 97}
    indexes = {daily["markets"][c]: pd.Series([100, end], days) for c, end in levels.items()}
    indexes[daily["benchmark"]["id"]] = pd.Series([100, 110], days)
    assert s.daily_equity(indexes, [])["share_mover"] == "IND"
    assert s.daily_equity(indexes, [], "msci")["share_mover"] == "POL"
    assert "share_mover" not in s.equity()


def test_ecb_same_day_cross_and_shared_window():
    # 10 BRL per EUR, 2 USD per EUR -> 5 BRL per USD. A move to 6.25 is a 20% USD loss.
    text = """<root xmlns="test"><Cube>
    <Cube time="2026-01-02"><Cube currency="USD" rate="2"/><Cube currency="BRL" rate="10"/>
      <Cube currency="INR" rate="20"/></Cube>
    <Cube time="2026-01-05"><Cube currency="BRL" rate="12.5"/><Cube currency="USD" rate="2"/></Cube>
    <Cube time="2026-01-06"><Cube currency="USD" rate="0"/><Cube currency="BRL" rate="9"/></Cube>
    <Cube time="2026-01-07"><Cube currency="USD" rate="1"/><Cube currency="BRL" rate="12"/></Cube>
    </Cube></root>"""
    obs = ecb.parse(text, countries())
    assert obs.value.tolist() == [10, 5, 6.25, 12]
    assert not obs.is_projection.any()
    rates = monitor.currencies(obs, ["BRA", "IND", "SAU"], pd.Timestamp("2026-01-06"))
    assert rates["end"] == pd.Timestamp("2026-01-05") and not rates["stale"]
    assert rates["returns"][1][0] == pytest.approx(-20)
    assert np.isnan(rates["returns"][1][1:]).all() and np.isnan(rates["returns"][5]).all()
    stale = monitor.currencies(obs, ["BRA"], pd.Timestamp("2026-01-13"))
    assert stale["stale"] and np.isnan(stale["returns"][1]).all()


def test_five_and_twenty_fixings_and_no_projection():
    obs = frame([{"country": "BRA", "series": "ecb_fx_usd", "source": SOURCE, "obs_date": d,
                  "is_projection": i == 21, "value": {0: 6, 15: 4, 21: 50}.get(i, 5)}
                 for i, d in enumerate(pd.bdate_range("2026-01-01", periods=22))])
    rates = monitor.currencies(obs, ["BRA"], obs.obs_date.max())
    assert rates["returns"][20][0] == pytest.approx(20)
    assert rates["returns"][5][0] == pytest.approx(-20)
    assert rates["returns"][1][0] == 0


def test_watch_and_score_changes_require_comparable_data():
    scores = np.array([[30, 34], [30, 39], [10, np.nan], [np.nan, 50]])
    effective = np.array([[[1, 0], [1, 0]], [[1, 0], [0, 1]], [[1, 0], [1, 0]], [[0, 1], [0, 1]]])
    moves = monitor.score_moves(scores, effective, 1, 0)
    assert moves[0] == 4 and np.isnan(moves[1:]).all()
    assert monitor.signals("Elevated", 3, -2) == ["level", "rise", "fx"]
    assert monitor.signals("Lower", 2.9, -1.99) == monitor.signals(None, None, None) == []
    avg = monitor.average_history(scores)
    assert np.isnan(avg[0]) and avg[1] == 41
    assert np.isnan(monitor.average_history(scores[[2]])).all()


def test_whole_fund_basis_points_and_dollar_effects():
    # 2% at −10%, 1% at +5% and 1% missing. Net −0.15% of $200bn = −15 bp, −$300m.
    result = portfolio.currency_effect(np.array([2, 1, 1]), np.array([-10, 5, np.nan]), 200)
    assert result == {"bps": -15, "usd_m": -300, "covered_weight": 3, "covered_share": 0.75}
    assert portfolio.fund_impact(0.001, 100) == {"bps": 0.1, "usd_m": 1}
    assert portfolio.fund_impact(-1, None) == {"bps": -100, "usd_m": None}
    missing = portfolio.currency_effect(np.array([1]), np.array([np.nan]), 10)
    assert missing["bps"] is None and missing["usd_m"] is None and missing["covered_weight"] == 0


def zipped(name, contents):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr(name, contents)
    return stream.getvalue()


def test_bis_bulk_filters_date_frequency_country_and_series():
    data = zipped("WS_XRU_csv_col.csv", "Series,2005-01-01,2006-01-01,2006-01-02,2006-01,2006-Q1\n"
                  "D:BR:BRL:A,1,2,,4,5\nM:BR:BRL:E,3,4,5,6,7\nD:US:USD:A,1,1,1,1,1\n")
    rows = bis.bulk(data, "WS_XRU", {"D:BR:BRL:A": "BRA"}, "D", "2006-01-01")
    assert rows.to_dict("records") == [{"country": "BRA", "obs_date": pd.Timestamp("2006-01-01"), "value": 2}]
    data = zipped("WS_CBPOL_csv_col.csv", "Series,2024-02,2024-03,2024-02-01\nM:BR,5,,6\n")
    rows = bis.bulk(data, "WS_CBPOL", {"M:BR": "BRA"}, "M", "2005-01")
    assert rows.obs_date.tolist() == [pd.Timestamp("2024-02-29")]


def test_verify_separate_flat_csv():
    data = zipped("x.csv", "FREQ:Frequency,REF_AREA:Area,CURRENCY,COLLECTION,TIME_PERIOD,OBS_VALUE\n"
                  "D: Daily,BR: Brazil,BRL: Real,A,2026-01-02,5\nD,BR,BRL,E,2026-01-02,9\n")
    assert verify.flat_bis(data, "fx", countries(), date(2026, 1, 3))["BRA"] == {date(2026, 1, 2): 5}


def test_independent_ecb_check_detects_an_inverted_return_and_a_wrong_date():
    # BRL goes from USD 0.20 to 0.16. The USD return is -20%, not +25%.
    history = "".join(f"2026-01-{n:02d},2,10\n" for n in range(1, 21))
    data = zipped("eurofxref-hist.csv", f"Date,USD,BRL\n{history}2026-01-21,2,12.5\n")
    page = {"monitor": {"fx_end": "2026-01-21", "fx_starts": {1: "2026-01-20", 5: "2026-01-16", 20: "2026-01-01"}},
            "countries": [{"currency": "BRL", "fx_moves": {1: -20, 5: -20, 20: -20}},
                          {"currency": "SAR", "fx_moves": {1: None, 5: None, 20: None}}]}
    assert verify.compare_ecb(page, data, date(2026, 1, 21)) == (3, [])
    page["countries"][0]["fx_moves"][5] = 25
    page["monitor"]["fx_end"] = "2026-01-22"
    assert len(verify.compare_ecb(page, data, date(2026, 1, 21))[1]) == 2
    # A currency the ECB leaves out counts at its own source's last rate, at most five days old: 24, then 30 for one dollar.
    page = {"monitor": page["monitor"] | {"fx_end": "2026-01-21"}, "countries": [{"currency": "TWD", "fx_moves": {1: 0, 5: -20, 20: None}}]}
    assert verify.compare_ecb(page, data, date(2026, 1, 21), {"TWD": {date(2026, 1, 16): 24, date(2026, 1, 19): 30}}) == (2, [])


def test_timer_runs_even_when_download_cache_is_warm(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main, "schedule", {})
    monkeypatch.setattr(main.refresh, "run", lambda force, with_headlines: calls.append((force, with_headlines)) or [])
    async def once():
        task = asyncio.create_task(main.refresh_forever(6))
        try:
            for _ in range(100):
                if main.schedule.get("next_refresh") and calls:
                    break
                await asyncio.sleep(0.01)
            assert calls == [(True, False)] and main.schedule["refresh_failed"] and not main.schedule["refreshing"]
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    asyncio.run(once())


def test_a_restart_counts_from_the_last_scores_not_from_the_last_headlines(tmp_path, monkeypatch):
    """Scores from five hours ago are due in one hour, although headlines were saved a moment ago."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main, "schedule", {})
    monkeypatch.setattr(main.refresh, "run", lambda force, with_headlines: pytest.fail("nothing is due yet"))
    store.save([(SOURCE, frame([]), [])])
    with duckdb.connect(str(store.db_path())) as con:
        con.execute("UPDATE refresh_log SET run_at = run_at - INTERVAL 5 HOUR")
    store.save([], news=(gdelt.NAME, pd.DataFrame(columns=gdelt.COLUMNS), []))

    async def start():
        task = asyncio.create_task(main.refresh_forever(6))
        for _ in range(100):
            if main.schedule.get("next_refresh"):
                break
            await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    asyncio.run(start())
    wait = pd.Timestamp(main.schedule["next_refresh"]) - pd.Timestamp.now("UTC")
    assert pd.Timedelta(minutes=59) < wait <= pd.Timedelta(minutes=60)
    assert main.health()["live_revision"].endswith(store.last_download(gdelt.NAME).isoformat())


@pytest.fixture
def clock(tmp_path, monkeypatch):
    """Control the wall clock without sleeping or changing any other module's dates."""
    class Clock:
        time = datetime(2026, 1, 2, 9, tzinfo=timezone.utc)

        @classmethod
        def now(cls, zone):
            return cls.time.astimezone(zone)

        @classmethod
        def today(cls):
            return cls.time.date()

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(main, "datetime", Clock)
    monkeypatch.setattr(main, "date", Clock)
    monkeypatch.setattr(main, "schedule", {})
    return Clock


@pytest.mark.parametrize("headlines", [True, False])
def test_timers_catch_up_once_after_sleep(clock, monkeypatch, headlines):
    started = clock.time
    waits, calls = [], []

    async def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 2:
            raise asyncio.CancelledError
        clock.time += timedelta(hours=14)   # several rounds missed during one short timer

    def collect(**kwargs):
        calls.append(clock.time)
        return []

    store.db_path().touch()
    monkeypatch.setattr(main.asyncio, "sleep", sleep)
    monkeypatch.setattr(main.headlines, "collect", collect)
    monkeypatch.setattr(main.store, "last_download", lambda ignore: None)
    monkeypatch.setattr(main.refresh, "run", collect)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main.headlines_forever(15) if headlines else main.refresh_forever(6))
    assert waits == [60, 60]
    assert calls == [started, started + timedelta(hours=14)]


def test_complete_failure_retries_then_backs_off_and_resets(clock, monkeypatch):
    waits = []
    outcomes = iter([RuntimeError("offline"), [], [], [], [True], []])

    def download(**kwargs):
        result = next(outcomes)
        if isinstance(result, Exception):
            raise result
        return result

    async def advance(due):
        waits.append((due - clock.time).total_seconds() / 60)
        if len(waits) == 7:
            raise asyncio.CancelledError
        clock.time = due

    monkeypatch.setattr(main.refresh, "run", download)
    monkeypatch.setattr(main.refresh, "has_scored_data", bool)
    monkeypatch.setattr(main, "wait_until", advance)
    before = main.health()["live_revision"]
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main.refresh_forever(1))
    assert waits == [0, 15, 30, 60, 60, 60, 15]
    assert main.health()["live_revision"] != before
    assert main.health()["live_revision"].endswith(clock.time.isoformat())


def test_live_revision_ignores_headlines_but_changes_at_midnight(clock, monkeypatch):
    monkeypatch.setattr(store, "last_download", lambda ignore: pytest.fail("health must not query the database"))
    before = main.health()
    store.save([], news=(gdelt.NAME, pd.DataFrame(columns=gdelt.COLUMNS), []))
    after = main.health()
    assert before["revision"] != after["revision"]
    assert before["live_revision"] == after["live_revision"]
    clock.time += timedelta(days=1)
    assert main.health()["live_revision"] != after["live_revision"]


def test_headline_timer_waits_for_scores_and_survives_a_failure(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    def broken():
        calls.append(1)
        raise RuntimeError("broken")
    monkeypatch.setattr(main.headlines, "collect", broken)

    async def run():
        task = asyncio.create_task(main.headlines_forever(0.0001))
        await asyncio.sleep(0.05)
        assert calls == []                       # no scores yet, so no headlines
        (tmp_path / "monitor.duckdb").touch()
        for _ in range(200):
            if len(calls) >= 2:
                break
            await asyncio.sleep(0.01)
        assert len(calls) >= 2 and not task.done()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    asyncio.run(run())
