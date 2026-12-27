"""The sentences on each page, against text written out by hand."""
import pytest

from app import summary


def market(name, score, band, year=None, month=None, **more):
    return {"name": name, "score": score, "band": band, "change_12m": year, "change_30d": month, "included": True, **more}


def test_overview_names_the_highest_market_and_the_bands_worth_watching():
    rows = [market("Alpha", 60.0, "High", 5.0, 0.2), market("Beta", 45.0, "Elevated", -0.4, 1.5),
            market("Gamma", 41.0, "Elevated", 0, -2.0), market("Delta", 20.0, "Lower", 1.0, None)]
    assert summary.overview(rows, 41.5, 2.0) == {
        "title": "Alpha has the highest risk score, up 5.0 points in a year",
        "text": "Alpha is in the High band; Beta and Gamma are in the Elevated band; the other one scores lower. "
                "The average is 41.5 out of 100, up 2.0 points in a year. "
                "Beta rose most in the last 30 days, by 1.5 points."}


def test_overview_without_anything_to_report():
    rows = [market("Alpha", 20.0, "Lower", 0.9, -1.0), market("Beta", 10.0, "Lower", None, 0.0),
            market("Gamma", None, None)]
    assert summary.overview(rows, 15.0, None) == {
        "title": "Alpha has the highest risk score, little changed in a year",
        "text": "No market is in the Elevated or High band. The average is 15.0 out of 100. "
                "No score rose in the last 30 days."}
    empty = summary.overview([market("Gamma", None, None)], None, None)
    assert empty["title"] == "No market has enough data for a score yet"


@pytest.mark.parametrize("rank, words", [(1, "highest"), (2, "second highest"), (5, "fifth highest"),
                                         (6, "fifth lowest"), (9, "second lowest"), (10, "lowest")])
def test_place_counts_from_the_nearer_end(rank, words):
    assert summary.place(rank, 10) == words


def test_country_explains_the_level_and_the_change():
    alpha = market("Alpha", 44.0, "Elevated", year=-3.0, month=6.0, rank=2.0)
    top = {"covers": "Growth and jobs", "contribution": 32}
    moves = [{"short": "Inflation", "delta": -9.0}, {"short": "GDP growth", "delta": 7.25}, {"short": "Debt", "delta": 1.0}]
    driver = summary.leading(moves, alpha["change_30d"])
    # Inflation moved most but offset the rise.
    assert driver["short"] == "GDP growth"
    assert summary.country(alpha, top, driver, 10, "FTSE Russell") == (
        "Alpha scores 44.0 out of 100 (Elevated), the second highest of the ten emerging markets. "
        "The largest contribution is 32.0 points from growth and jobs. "
        "The score rose 6.0 points in 30 days. GDP growth added 7.3 points.")


def test_country_with_a_fall_no_change_no_history_or_no_score():
    def text(change, driver=None):
        s = market("Alpha", 30.0, "Moderate", month=change, rank=3.0)
        return summary.country(s, None, driver, 3, "FTSE Russell")
    start = "Alpha scores 30.0 out of 100 (Moderate), the lowest of the three emerging markets. "
    assert text(-2.5, {"short": "Inflation", "delta": -2.0}) == start + (
        "The score fell 2.5 points in 30 days. Inflation removed 2.0 points.")
    assert text(-0.9) == start + "The score fell 0.9 points in 30 days."
    assert text(0) == start + "The score is unchanged over 30 days."
    assert text(None) == start + "There is no comparable score from 30 days ago."
    assert summary.country(market("Alpha", None, None), None, None, 9, "MSCI").startswith("Alpha has too little data")


def test_country_outside_the_emerging_list_says_so_and_gets_no_place():
    s = market("Alpha", 30.0, "Moderate", month=0, rank=None, included=False, class_name="Developed")
    assert summary.country(s, None, None, 9, "FTSE Russell") == (
        "Alpha scores 30.0 out of 100 (Moderate). The score is unchanged over 30 days. "
        "FTSE Russell classes it as developed, so it is left out of the emerging market averages and ranks.")


def test_portfolio_compares_with_an_equal_split():
    countries = [{"name": "Alpha", "score_money": 0.25, "risk_share": 0.4}, {"name": "Beta", "score_money": 0.75, "risk_share": 0.6}]
    assert summary.portfolio(36.0, 31.5, 10, countries, 1) == (
        "This mix scores 36.0 out of 100, 4.5 points above an equal split across the ten emerging markets (31.5). "
        "Beta adds the most risk: 60% of the score from 75% of the holdings.")
    assert summary.portfolio(31.4, 31.5, 9, countries[:1], 0.8) == (
        "This mix scores 31.4 out of 100, about the same as an equal split across the nine emerging markets (31.5). "
        "20% of the holdings have no score and are left out.")
    assert summary.portfolio(31.4, None, 0, countries, 0.9, "calpers") == (
        "These holdings score 31.4 out of 100. Beta adds the most risk: 60% of the score from 75% of the scored holdings. "
        "10% of the holdings have no score and are left out.")
    assert summary.portfolio(36.0, None, 0, countries[:1], 1) == "This mix scores 36.0 out of 100."
    assert summary.portfolio(None, None, 0, [], 0) == "None of these markets has a score yet."


def test_scenarios_name_the_largest_loss():
    tests = [{"name": "One", "impact": -0.5, "usd_m": -500.0}, {"name": "Two", "impact": -1.25, "usd_m": -1250.0},
             {"name": "Three", "impact": None, "usd_m": None}]
    end = " The tests are separate and should not be added up."
    assert summary.scenarios(tests) == "The largest loss is in the test “Two”: 1.25% of the whole fund, or $1.25 billion." + end
    assert summary.scenarios([{**tests[1], "usd_m": None}]) == "The largest loss is in the test “Two”: 1.25% of the whole fund." + end
    assert summary.scenarios([{"name": "Gain", "impact": 0.2, "usd_m": 1.0}]) == "None of the tests shows a loss for these holdings."
    assert summary.scenarios(tests[2:]) == "None of the tests can be estimated for these holdings."
    assert "1.25% of all public equity, or $1.25 billion" in summary.scenarios(tests, "all public equity")


@pytest.mark.parametrize("millions, words", [(2560.22, "2.56 billion"), (999.4, "999 million"), (9.96, "10.0 million"),
                                             (0.23, "0.2 million")])
def test_dollars(millions, words):
    assert summary.dollars(millions) == words
