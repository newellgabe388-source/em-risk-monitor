"""Parsing, derived indicators, provider failure and storage."""
import json
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pytest
import yaml

from app import config, derive, refresh, store
from app.http import FetchError, Http
from app.providers import PROVIDERS, bis, gdelt, gpr, imf, world_bank
from app.providers.base import frame


def http(tmp_path, handler, **kw):
    return Http(tmp_path / "cache", transport=httpx.MockTransport(handler), sleep=lambda s: None, min_interval=0, **kw)


# ---- parsing ---------------------------------------------------------------------------------

def test_world_bank_parse_drops_nulls_and_keeps_provenance():
    body = [{"page": 1, "pages": 1, "lastupdated": "2026-01-02"},
            [{"countryiso3code": "BRA", "date": "2024", "value": 7.5},
             {"countryiso3code": "BRA", "date": "2025", "value": None}]]
    df = frame(world_bank.parse(json.dumps(body), "unemployment", "SL.UEM.TOTL.ZS", "%"))
    assert len(df) == 1
    row = df.iloc[0]
    assert (row.value, row.obs_date, row.published_at) == (7.5, pd.Timestamp("2024-12-31"), "2026-01-02")
    assert row.source_url == "https://data.worldbank.org/indicator/SL.UEM.TOTL.ZS"
    governance = world_bank.parse(json.dumps(body), "rule_of_law", "GOV_WGI_RL.EST", "index")[0]
    assert governance["source_url"].startswith("https://databank.worldbank.org/source/worldwide-governance-indicators/")


def test_world_bank_error_body_and_paging_are_errors():
    with pytest.raises(FetchError, match="Invalid value"):
        world_bank.parse('[{"message":[{"id":"120","key":"x","value":"Invalid value"}]}]', "x", "X", "")
    with pytest.raises(FetchError, match="several pages"):
        world_bank.parse('[{"pages":2},[]]', "x", "X", "")


def test_imf_marks_current_year_and_later_as_projection():
    body = json.dumps({"values": {"NGDP_RPCH": {"BRA": {"2025": 2.0, "2026": 1.5, "2027": 1.8}, "USA": {"2025": 9}}}})
    df = frame(imf.parse(body, "gdp_growth", "NGDP_RPCH", "%", {"BRA"}, 2026))
    assert df["is_projection"].tolist() == [False, True, True] and set(df["country"]) == {"BRA"}


def test_imf_edition_and_publication_date_are_kept():
    about = json.dumps({"indicators": {"X": {"source": "World Economic Outlook (October 2026)",
                                             "last-modified": "2026-10-08 14:43:32"}}})
    vintage = imf.parse_vintage(about, "X")
    assert vintage == ("World Economic Outlook (October 2026)", "2026-10-08")
    row = imf.parse('{"values":{"X":{"BRA":{"2025":1}}}}', "x", "X", "%", {"BRA"}, 2026, *vintage)[0]
    assert row["published_at"] == "2026-10-08" and row["source_series"].endswith("(October 2026) X")


def test_bis_parse_monthly_dates_and_blanks():
    text = "FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE\nM,BR,2026-02,15\nM,BR,2026-03,NaN\nM,US,2026-02,4\n"
    df = bis.parse(text, "policy_rate", "WS_CBPOL", "M", "%", {"BR": "BRA"})
    assert df[["country", "obs_date", "value"]].values.tolist() == [["BRA", pd.Timestamp("2026-02-28"), 15.0]]


# ---- HTTP failure ----------------------------------------------------------------------------

def test_retries_then_succeeds_and_caches(tmp_path):
    calls = []

    def handler(_):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, text="ok")
    h = http(tmp_path, handler)
    assert h.get("https://x.test/a") == "ok" and h.get("https://x.test/a") == "ok" and len(calls) == 3


def test_gives_up_after_retries_and_does_not_retry_client_errors(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429 if "busy" in str(request.url) else 404)
    h = http(tmp_path, handler, retries=2)
    with pytest.raises(FetchError, match="429 after 3 attempts"):
        h.get("https://x.test/busy")
    with pytest.raises(FetchError, match="404"):
        h.get("https://x.test/gone")
    assert len(calls) == 4


@pytest.mark.parametrize("provider", PROVIDERS, ids=lambda p: p.NAME)
@pytest.mark.parametrize("answer", ["<html>maintenance</html>", "<html>maintenance", "{}", "a,b\n1,2\n"])
def test_provider_reports_garbage_instead_of_raising_or_caching_it(tmp_path, provider, answer):
    h = http(tmp_path, lambda _: httpx.Response(200, text=answer))
    df, errors = provider.fetch(config.countries(), h)
    assert df.empty and errors and not list((tmp_path / "cache").iterdir())


# ---- derived indicators ----------------------------------------------------------------------

def test_fx_drawdown_and_volatility():
    days = pd.bdate_range("2024-01-01", periods=300)
    fx = pd.Series(5.0, days)
    fx.iloc[-1] = 6.25   # local currency per USD rises 25% -> USD value falls 20%
    assert derive.fx_drawdown(fx).iloc[-1] == pytest.approx(-20)
    assert derive.fx_volatility(pd.Series(5.0, days)).iloc[-1] == 0
    # returns alternating +r, -r: sample standard deviation is r * sqrt(90/89)
    r = 0.01
    zigzag = pd.Series(np.exp(-r * (np.arange(300) % 2)), days)
    assert derive.fx_volatility(zigzag).iloc[-1] == pytest.approx(r * np.sqrt(90 / 89) * np.sqrt(252) * 100)


def test_momentum_matches_by_date_not_by_position():
    months = pd.date_range("2024-01-31", periods=14, freq="ME")
    cpi = pd.Series(range(14), months, dtype=float).drop(months[5])
    out = derive.inflation_momentum(cpi)
    assert out.index.tolist() == [months[12], months[13]] and out.tolist() == [12, 12]


def test_dollar_beta_recovers_a_known_slope_and_needs_enough_months():
    rng = np.random.default_rng(3)
    months = pd.date_range("2020-01-31", periods=61, freq="ME")
    dollar = pd.Series(np.exp(np.cumsum(rng.normal(0, 0.02, 61))), months)
    fx = dollar ** 1.5          # local currency per USD, so the currency's USD value moves by -1.5
    out = derive.dollar_beta(fx, dollar, months[-1])
    assert out["beta"] == pytest.approx(-1.5) and out["se"] == pytest.approx(0, abs=1e-9) and out["n"] == 60
    assert derive.dollar_beta(fx[-20:], dollar, months[-1]) is None
    noisy = fx * np.exp(rng.normal(0, 0.01, 61))
    out = derive.dollar_beta(noisy, dollar, months[-1])
    x, y = np.log(dollar).diff().dropna(), np.log(1 / noisy).diff().dropna()
    (slope, _), cov = np.polyfit(x, y, 1, cov=True)     # an independent implementation
    assert out["beta"] == pytest.approx(slope) and out["se"] == pytest.approx(np.sqrt(cov[0, 0]))


def test_fit_by_hand():
    # x = -1, 0, 1 and y = -1, 1, 0 (as it happens): slope = (1 + 0) / 2 = 0.5. The line gives -0.5, 0, 0.5, so the errors are
    # -0.5, 1, -0.5 with a sum of squares of 1.5. One degree of freedom: standard error = sqrt(1.5 / 1 / 2) = 0.866.
    out = derive.fit(pd.Series([-1.0, 1.0, 0.0]), pd.Series([-1.0, 0.0, 1.0]))
    assert out == {"beta": pytest.approx(0.5), "se": pytest.approx(np.sqrt(0.75)), "n": 3}


def test_worst_fall():
    days = pd.bdate_range("2010-01-01", periods=200)
    fx = pd.Series(4.0, days)
    fx.iloc[100:] = 5.0         # USD value falls from 0.25 to 0.20
    out = derive.worst_fall(fx)
    assert out["value"] == pytest.approx(-20) and out["date"] == days[100]
    assert derive.worst_fall(pd.Series(np.linspace(5, 4, 200), days))["value"] == 0   # only ever rose


def test_net_fuel_exports_uses_latest_complete_year():
    year = pd.to_datetime(["2023-12-31", "2024-12-31"])
    raw = {"fuel_export_share": pd.Series([10.0, 50.0], year), "fuel_import_share": pd.Series([20.0], year[:1]),
           "goods_exports": pd.Series([300.0, 300.0], year), "goods_imports": pd.Series([200.0, 200.0], year),
           "gdp_usd": pd.Series([1000.0, 1000.0], year)}
    out = derive.net_fuel_exports(raw, pd.Timestamp("2025-06-30"))
    # 10% of 300 = 30, less 20% of 200 = 40, is -10, or -1% of 1000
    assert out == {"value": pytest.approx(-1), "date": year[0]}
    assert derive.net_fuel_exports(raw, pd.Timestamp("2030-01-01")) is None
    assert derive.net_fuel_exports({}, year[1]) is None


# ---- storage ---------------------------------------------------------------------------------

def rows(country, value, source="IMF"):
    return frame([{"country": country, "series": "gov_debt", "obs_date": "2024-12-31", "value": value, "unit": "%",
                   "freq": "A", "source": source, "source_series": "s", "source_url": None, "published_at": None,
                   "is_projection": False}])


def test_only_series_that_cannot_be_downloaded_again_keep_their_old_values(tmp_path):
    db = tmp_path / "t.duckdb"
    row = lambda series, day: rows("TWN", 1.0).assign(series=series, obs_date=pd.Timestamp(day))
    store.save([("X", pd.concat([row("taiex", "2026-11-30"), row("gov_debt", "2025-12-31")]), [])], db)
    store.save([("X", pd.concat([row("taiex", "2026-12-01"), row("gov_debt", "2026-12-31")]), [])], db)
    assert store.load(db)[0].groupby("series")["obs_date"].count().to_dict() == {"gov_debt": 1, "taiex": 2}


def test_failed_refresh_keeps_last_good_data(tmp_path):
    db = tmp_path / "t.duckdb"
    store.save([("IMF", pd.concat([rows("BRA", 80), rows("IND", 81)]), [])], db)
    store.save([("IMF", rows("BRA", 85), ["IND failed"])], db)
    store.save([("IMF", frame([]), ["down"])], db)
    obs, log = store.load(db)
    assert obs.set_index("country")["value"].to_dict() == {"BRA": 85, "IND": 81}
    assert log["status"].tolist() == ["failed", "partial", "ok"]


# ---- configuration ---------------------------------------------------------------------------

def test_config_rejects_bad_weights_and_curves():
    path = config.ROOT / "config" / "risk_model.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["categories"][0]["weight"] = 0.5
    with pytest.raises(ValueError, match="Category weights"):
        config.parse_model(raw)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["categories"][0]["indicators"][0]["points"] = [[6, 0], [-2, 100]]
    with pytest.raises(ValueError, match="increasing"):
        config.parse_model(raw)


@pytest.mark.parametrize("name, change, message", [
    ("usd", {"params": {"shock": {"values": [50, 0, 30]}}}, "outside its limits"),
    ("usd", {"params": {}}, "exactly these params"),
    ("usd", {"asset": "gold"}, "needs an asset"),
    ("rates", {"category": "weather"}, "valid category"),
    ("taiwan", {"market": "XXX"}, "a market from countries.yaml"),
    ("early2020", {"start": "2020-04-30"}, "a later end"),
    ("early2020", {"end": "2020-03-30"}, "last day of a month")])
def test_scenario_config_is_checked(name, change, message):
    raw = yaml.safe_load((config.ROOT / "config" / "scenarios.yaml").read_text(encoding="utf-8"))
    next(s for s in raw["scenarios"] if s["id"] == name).update(change)
    with pytest.raises(ValueError, match=message):
        config.parse_scenarios(raw, {"external", "sovereign"}, {"TWN"})


def test_a_mistake_in_a_settings_file_is_one_sentence(monkeypatch, capsys):
    assert config.problem() is None
    raw, factors, codes = config.news(), {c.id for c in config.model().categories}, {c.iso3 for c in config.countries()}
    monkeypatch.setattr(config, "news", lambda: config.parse_news(raw, factors, codes | {"XYZ"}))
    assert config.problem().startswith("A settings file has a mistake. news.yaml: names must") and config.problem().endswith("only: XYZ")
    assert refresh.main() == 1 and capsys.readouterr().out == config.problem() + "\n"


def test_a_text_that_yaml_cuts_off_at_a_comma_is_a_mistake(tmp_path):
    file = tmp_path / "notes.yaml"
    file.write_text("GRC: {text: Moved on September 21, 2026 at last.}\nHUN: {text: null}", encoding="utf-8")
    with pytest.raises(ValueError, match="notes.yaml: a text with a comma needs quotes.* 2026 at last"):
        config.read(file)


def test_every_connected_indicator_has_a_source_and_is_documented():
    calculated = {"inflation", "fx_vol", "fx_drawdown", "real_policy_rate", "inflation_momentum", "geopolitical_risk"}
    supplied = set(world_bank.SERIES) | set(imf.SERIES) | calculated
    assert {i.id for i in config.model().indicators if i.connected} == supplied
    text = Path(config.ROOT / "RISK_METHODOLOGY.md").read_text(encoding="utf-8")
    for i in config.model().indicators:
        assert f"`{i.id}`" in text and f"`{i.id}`{'' if i.connected else '*'} {i.weight:.0%}" in text
