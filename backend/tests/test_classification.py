"""Which markets are averaged and ranked. The list may change that, and nothing else."""
import copy

import numpy as np
import pandas as pd
import pytest
import yaml
from fastapi.testclient import TestClient

from app import scoring, store
from app.config import ROOT, Country, classifications, countries, parse_classifications, scheme
from app.main import app
from app.service import Service
from tests.synthetic import SOURCE, build

TODAY = pd.Timestamp("2026-12-01")
LOG = pd.DataFrame(columns=["run_at", "source", "status", "rows", "errors"])


@pytest.fixture(scope="module")
def service():
    return Service(build(TODAY).assign(retrieved_at=TODAY), LOG, TODAY)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    mp.setenv("DATA_DIR", str(tmp_path_factory.mktemp("data")))
    store.save([(SOURCE, build(pd.Timestamp.today().normalize()), [])])
    yield TestClient(app, base_url="http://127.0.0.1")
    mp.undo()


def rows(body):
    return {c["iso3"]: c for c in body["countries"]}


def test_poland_is_developed_for_ftse_and_emerging_for_msci():
    assert next(iter(classifications())) == "ftse" == scheme().id
    ftse, msci = scheme("ftse").markets["POL"], scheme("msci").markets["POL"]
    assert (ftse.name, ftse.emerging, ftse.since) == ("Developed", False, "September 2018")
    assert (msci.name, msci.emerging) == ("Emerging", True)
    # A market nobody listed is not treated as emerging by accident.
    assert not scheme().emerging("USA")
    assert all(s.published and s.checked and s.url.startswith("https://") and s.document for s in classifications().values())


def test_the_default_leaves_poland_out_of_averages_and_ranks_but_keeps_everything_about_it(client):
    body = client.get("/api/overview").json()
    poland, listed = rows(body)["POL"], [c for c in body["countries"] if c["included"]]
    assert body["classification"]["id"] == "ftse" and not poland["included"] and poland["class_name"] == "Developed"
    assert poland["rank"] is None and poland["rank_range"] == [None, None]
    assert poland["score"] is not None and len(poland["trend"]) == 13 and body["countries"][-1]["iso3"] == "POL"
    # The average by hand, from the markets on the list only. Including Poland would give another number.
    by_hand = sum(c["score"] for c in listed) / len(listed)
    assert body["monitor"]["average"] == pytest.approx(by_hand, abs=0.06)
    assert abs((sum(c["score"] for c in listed) + poland["score"]) / (len(listed) + 1) - by_hand) > 0.1
    assert "POL" not in {m["iso3"] for m in body["movers"]}
    for f in body["factors"]:
        scores = [c["categories"][f["id"]] for c in listed]
        assert f["average"] == pytest.approx(sum(scores) / len(scores), abs=0.06)

    page = client.get("/api/countries/POL").json()
    assert len(page["history"]) > 100 and page["summary"]["score"] == poland["score"]
    assert "FTSE Russell classes it as developed, so it is left out" in page["text"]
    assert [(c["id"], c["emerging"]) for c in page["classes"]] == [("ftse", False), ("msci", True)]
    assert "not ranked because its class on the chosen list is Developed" in client.get(
        "/api/countries/POL/briefing").json()["facts"][0]["text"]
    assert client.get("/api/countries/POL/data.csv").status_code == 200
    assert client.get("/api/portfolio?holdings=POL:5").json()["score"] == poland["score"]


def test_the_msci_list_ranks_poland_and_changes_no_score(client):
    ftse, msci = (client.get(f"/api/overview{q}").json() for q in ("", "?classification=msci"))
    a, b = rows(ftse), rows(msci)
    assert b["POL"]["included"] and b["POL"]["rank"] is not None and msci["classification"]["id"] == "msci"
    assert msci["monitor"]["scored"] == ftse["monitor"]["scored"] + 1
    same = ("score", "band", "coverage", "categories", "change_12m", "change_30d", "bounds", "weight_range", "signals")
    for iso3 in a:
        assert {k: a[iso3][k] for k in same} == {k: b[iso3][k] for k in same}
    assert client.get("/api/overview?classification=other").status_code == 422


def test_rank_ranges_cover_only_the_ranked_markets(service):
    for name in classifications():
        s = service.scored(None, name)
        n = int(s["inside"].sum())
        assert sorted(s["rank"][s["inside"]]) == list(range(1, n + 1))
        assert np.nanmax(s["sens"]["rank_high"]) <= n and np.isnan(s["sens"]["rank_high"][~s["inside"]]).all()


def test_weight_sensitivity_ranks_only_the_marked_rows():
    """Three markets, one indicator: scores 10, 50 and 90 whatever the weights are. Without the last, 50 ranks first."""
    args = (np.array([10.0, 50.0, 90.0])[:, None], np.array([0]), np.array([1.0]), np.array([1.0]), 0.5, 0.6)
    every = scoring.weight_sensitivity(*args, draws=20)
    some = scoring.weight_sensitivity(*args, draws=20, ranked=np.array([True, True, False]))
    assert every["rank_low"].tolist() == [3, 2, 1]
    assert some["rank_low"][:2].tolist() == [2, 1] and np.isnan(some["rank_low"][2])
    assert some["score_low"].tolist() == pytest.approx([10, 50, 90])


RAW = yaml.safe_load((ROOT / "config" / "classifications.yaml").read_text(encoding="utf-8"))
CODES = {c.iso3 for c in countries()}


@pytest.mark.parametrize("change, message", [
    (lambda r: r["providers"][0]["markets"]["secondary"].remove("CHN"), "ftse has no class for CHN"),
    (lambda r: r["providers"][1]["markets"]["developed"].append("CHN"), "msci classifies CHN twice"),
    (lambda r: r["providers"][0]["markets"].update(frontier=["VNM"]), "unknown class 'frontier'"),
    (lambda r: r["providers"][0]["notes"].update(XXX={"text": "?"}), "notes on unlisted markets: XXX"),
    (lambda r: r.update(default="sp"), "default 'sp'"),
    (lambda r: [c.update(emerging=False) for c in r["providers"][1]["classes"]], "none of the covered markets"),
])
def test_a_wrong_classification_file_stops_the_start(change, message):
    raw = copy.deepcopy(RAW)
    change(raw)
    with pytest.raises(ValueError, match=message):
        parse_classifications(raw, CODES)


def test_a_new_market_needs_configuration_only():
    """Chile is not covered. Give the code a countries.yaml entry for it, and it is scored, ranked and stress-tested."""
    old = [c for c in countries() if c.iso3 != "CHL"]      # should it be covered one day
    markets = [*old, Country("CHL", "CL", "152", "Chile", "Latin America", "CLP")]
    s = Service(build(TODAY, markets=markets).assign(retrieved_at=TODAY), LOG, TODAY, countries=markets)
    before = Service(build(TODAY, markets=old).assign(retrieved_at=TODAY), LOG, TODAY, countries=old).overview()
    body = s.overview()
    assert rows(body)["CHL"]["included"] and rows(body)["CHL"]["rank"] is not None
    assert body["monitor"]["scored"] == before["monitor"]["scored"] + 1
    assert s.country("CHL")["classes"][0]["class_name"] == "Secondary Emerging"
    mix = s.mix("own", {"CHL": 2.0})
    assert s.portfolio(mix)["score"] == rows(body)["CHL"]["score"]
    assert s.scenarios(mix)["scenarios"][0]["impact"] is not None
