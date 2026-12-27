"""Expected numbers here were worked out by hand."""
import numpy as np
import pytest

from app import portfolio, scenarios

NAN = np.nan


def test_concentration_and_weighted_score():
    p = portfolio.analyse([10, 10, 20], [30, 60, 45])     # shares 1/4, 1/4, 1/2
    assert p.hhi == pytest.approx(0.375) and p.effective == pytest.approx(8 / 3)
    assert p.score == pytest.approx(45) and p.contribution.tolist() == pytest.approx([7.5, 15, 22.5])
    assert p.risk_share.sum() == pytest.approx(1) and p.top3 == pytest.approx(1)


def test_only_shares_matter_not_the_size_of_the_sleeve():
    a, b = portfolio.analyse([5, 15], [20, 60]), portfolio.analyse([25, 75], [20, 60])
    assert a.score == pytest.approx(50) == b.score and a.hhi == pytest.approx(b.hhi)


def test_equal_weights_give_one_over_n():
    p = portfolio.analyse([10] * 10, [50] * 10)
    assert p.effective == pytest.approx(10) and p.top3 == pytest.approx(0.3)


def test_unscored_country_is_left_out_and_reported():
    p = portfolio.analyse([50, 50], [40, NAN])
    assert p.score == pytest.approx(40) and p.scored_share == pytest.approx(0.5)
    assert np.isnan(p.contribution[1]) and p.hhi == pytest.approx(0.5)
    assert np.isnan(portfolio.analyse([1, 0], [NAN, 40]).score)


def test_bad_weights():
    for bad in ([0, 0], [-1, 5]):
        with pytest.raises(ValueError):
            portfolio.analyse(bad, [1, 1])


def test_dollar_scenario():
    r = scenarios.run("dollar_beta", {"shock": 10}, [{"beta": -1.2, "se": 0.1}, None])
    assert r.impact[0] == pytest.approx(-12)
    assert (r.low[0], r.high[0]) == (pytest.approx(-13.96), pytest.approx(-10.04))
    assert np.isnan(r.impact[1])


def test_tilted_scenario():
    x = [{"value": v} for v in (0, 50, 100)]
    r = scenarios.run("tilted", {"shock": 2, "sensitivity": 5, "tilt": 0.5}, x)
    assert r.impact.tolist() == pytest.approx([-5, -10, -15])
    assert scenarios.run("tilted", {"shock": 2, "sensitivity": 5, "tilt": 0}, x).impact.tolist() == [-10] * 3


def test_worst_fall_and_total_loss_floor():
    assert scenarios.run("worst_fall", {"shock": 50}, [{"value": -40}]).impact[0] == -20
    assert scenarios.run("tilted", {"shock": 10, "sensitivity": 15, "tilt": 0}, [{"value": 50}]).impact[0] == -100


def test_share_scenarios_multiply_the_fall_by_the_slope():
    # A slope of 1.4 with a standard error of 0.1, and a fall of 25%: -35%, and 1.4 +/- 0.196 gives -30.1% to -39.9%.
    for kind in ("share_beta", "spillover"):
        r = scenarios.run(kind, {"shock": 25}, [{"beta": 1.4, "se": 0.1}, {"beta": -0.2, "se": 0}, None])
        assert r.impact[:2].tolist() == pytest.approx([-35, 5]) and np.isnan(r.impact[2])
        assert (r.low[0], r.high[0]) == (pytest.approx(-39.9), pytest.approx(-30.1))
    assert scenarios.run("share_beta", {"shock": 70}, [{"beta": 2, "se": 0}]).impact[0] == -100


def test_a_replay_repeats_each_markets_own_return():
    r = scenarios.run("replay", {"shock": 50}, [{"value": -40}, {"value": 30}])
    assert r.impact.tolist() == [-20, 15] and r.low.tolist() == r.high.tolist() == r.impact.tolist()


def test_fuel_portfolio_range_scales_the_shared_assumption():
    # An exporter gains 6, an importer loses 3; held 50/50 the portfolio gains 1.5.
    r = scenarios.run("fuel_trade", {"shock": 30, "sensitivity": 1}, [{"value": 20}, {"value": -10}])
    total = scenarios.portfolio_impact(np.array([50, 50]), r)
    assert total["impact"] == pytest.approx(1.5)
    assert (total["low"], total["high"]) == (pytest.approx(0.75), pytest.approx(2.25))
    assert (r.low[1], r.high[1]) == (pytest.approx(-4.5), pytest.approx(-1.5))


def test_portfolio_impact_is_in_percent_of_the_whole_portfolio():
    r = scenarios.run("worst_fall", {"shock": 100}, [{"value": -40}, None])
    total = scenarios.portfolio_impact(np.array([10, 30]), r)
    assert total["impact"] == pytest.approx(-4) and total["estimated_share"] == pytest.approx(0.25)
    assert np.isnan(scenarios.portfolio_impact(np.array([0, 30]), r)["impact"])
