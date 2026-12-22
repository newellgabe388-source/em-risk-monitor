"""Expected numbers here were worked out by hand, not copied from the code's output."""
import numpy as np
import pytest

from app import scoring
from app.config import model

NAN = np.nan
# Two categories (weights 60/40), two indicators each (50/50 and 80/20).
CAT = np.array([0, 0, 1, 1])
IND_W = np.array([0.5, 0.5, 0.8, 0.2])
CAT_W = np.array([0.6, 0.4])


def run(row, min_cat=0.5, min_total=0.6):
    return scoring.score(np.array([row], float), CAT, IND_W, CAT_W, min_cat, min_total)


def test_normalise_debt_example_from_methodology():
    assert scoring.normalise(np.array([70.0]), [[20, 0], [100, 100]])[0] == 62.5


def test_normalise_clips_flips_and_keeps_missing():
    out = scoring.normalise(np.array([-10, 2, 9, NAN]), [[-2, 100], [6, 0]])
    assert out[:3].tolist() == [100, 50, 0] and np.isnan(out[3])


def test_two_sided_inflation_curve():
    points = next(i.points for i in model().indicators if i.id == "inflation")
    out = scoring.normalise(np.array([-2, 2, 12, 50]), points)
    assert out.tolist() == [50, 0, 50, 100]


def test_complete_data():
    r = run([20, 40, 50, 100])
    # categories: 30 and 0.8*50+0.2*100=60; overall 0.6*30+0.4*60=42
    assert r.categories[0].tolist() == pytest.approx([30, 60])
    assert r.score[0] == pytest.approx(42)
    assert r.contributions[0].tolist() == pytest.approx([6, 12, 16, 8])
    assert r.coverage[0] == pytest.approx(1) and r.low[0] == pytest.approx(42) == r.high[0]


def test_missing_indicator_reweights_inside_its_category():
    r = run([20, NAN, 50, 100])
    # category 1 becomes 20; overall 0.6*20+0.4*60=36; coverage 0.3+0.4=0.7
    assert r.score[0] == pytest.approx(36) and r.coverage[0] == pytest.approx(0.7)
    # bounds: 0.3*20 + 0.32*50 + 0.08*100 = 30, plus 30 points of unknown
    assert (r.low[0], r.high[0]) == (pytest.approx(30), pytest.approx(60))


def test_category_below_half_coverage_is_dropped_entirely():
    r = run([20, 40, NAN, 100])   # only 20% of category 2
    assert np.isnan(r.categories[0, 1]) and r.score[0] == pytest.approx(30)
    assert r.coverage[0] == pytest.approx(0.6) and r.effective_weights[0, 3] == 0


def test_country_below_total_coverage_gets_no_score():
    r = run([NAN, NAN, 50, 100])
    assert np.isnan(r.score[0]) and np.isnan(r.contributions[0]).all()
    assert np.isnan(run([NAN] * 4).score[0])


def test_properties_hold_on_random_data_with_gaps():
    m, rng = model(), np.random.default_rng(0)
    norm = rng.uniform(0, 100, (3000, len(m.indicators)))
    norm[rng.random(norm.shape) < 0.25] = NAN
    r = scoring.score(norm, m.category_index, m.indicator_weights, m.category_weights,
                      m.min_category_coverage, m.min_total_coverage)
    ok = ~np.isnan(r.score)
    assert 0 < ok.sum() < len(ok)
    assert np.allclose(r.contributions[ok].sum(axis=1), r.score[ok])
    assert np.allclose(r.effective_weights[ok].sum(axis=1), 1)
    assert (r.score[ok] >= r.low[ok] - 1e-9).all() and (r.score[ok] <= r.high[ok] + 1e-9).all()
    assert np.allclose(r.high - r.low, 100 * (1 - r.coverage))


def test_ranks():
    out = scoring.ranks(np.array([10, 30, NAN, 30]))
    assert out[[0, 1, 3]].tolist() == [3, 1, 1] and np.isnan(out[2])


def test_weight_sensitivity_is_repeatable_and_skips_unscored():
    norm = np.array([[20, 40, 50, 100], [NAN, NAN, 50, 100], [90, 90, 90, 90]], float)
    a, b = (scoring.weight_sensitivity(norm, CAT, IND_W, CAT_W, 0.5, 0.6, draws=200) for _ in range(2))
    assert np.array_equal(a["score_low"], b["score_low"], equal_nan=True)
    assert a["score_low"][0] < 42 < a["score_high"][0]
    assert np.isnan(a["score_low"][1])
    assert a["score_low"][2] == pytest.approx(90) == a["score_high"][2]   # same everywhere: weights cannot matter


def test_percentile_and_spearman():
    out = scoring.percentile_normalise(np.array([[10.0], [20.0], [20.0], [NAN], [90.0]]))[:, 0]
    assert out[[0, 1, 2, 4]].tolist() == [0, 50, 50, 100] and np.isnan(out[3])
    assert scoring.spearman(np.array([1.0, 2, 3]), np.array([9.0, 5, 1])) == pytest.approx(-1)
