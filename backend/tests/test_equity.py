"""Share market measures against values worked out by hand or by another method."""
import numpy as np
import pandas as pd
import pytest

from app import config, equity

MONTHS = pd.date_range("2024-12-31", periods=5, freq="ME")


def levels(*values, dates=None):
    return pd.Series(values, dates if dates is not None else pd.date_range("2024-12-31", periods=len(values), freq="ME"), dtype=float)


def test_annual_return_and_volatility_by_hand():
    assert equity.annualised(1.21, 2) == pytest.approx(0.10)          # 1.1 x 1.1
    # Returns 1%, 3%, 5%: mean 3%, squared distances 4, 0, 4, divided by n - 1 = 2 gives 4, so the deviation is 2%.
    r = pd.Series([0.01, 0.03, 0.05])
    assert equity.volatility(r, 12) == pytest.approx(0.02 * np.sqrt(12))
    # Cash earns 1% each time: the excess is 0%, 2%, 4% with mean 2% and deviation 2%.
    assert equity.sharpe(r, pd.Series([0.01] * 3), 12) == pytest.approx(np.sqrt(12))


def test_beta_by_hand_and_against_a_line_fit():
    bench, own = pd.Series([0.01, -0.01, 0.02, -0.02]), pd.Series([0.02, -0.02, 0.04, -0.04])
    assert equity.beta(own, bench) == pytest.approx(2)
    rng = np.random.default_rng(1)
    x = pd.Series(rng.normal(0, 0.04, 60))
    y = 0.7 * x + rng.normal(0, 0.02, 60)
    assert equity.beta(y, x) == pytest.approx(np.polyfit(x, y, 1)[0])


def test_value_at_risk_is_the_fifth_percentile_and_shortfall_the_average_beyond_it():
    r = pd.Series(np.arange(-20, 81) / 100)                           # 101 returns, -20% to +80%
    assert equity.value_at_risk(r) == pytest.approx(0.15)             # 5 of the 100 steps up from the lowest
    loss, tail = equity.expected_shortfall(r)
    assert (loss, tail) == (pytest.approx(0.175), 6)                  # average of 20, 19, 18, 17, 16 and 15


def test_drawdown_and_its_dates():
    s = levels(100, 120, 90, 60, 130, 117)
    assert equity.drawdown(s).round(4).tolist() == [0, 0, -0.25, -0.5, 0, -0.1]
    out = equity.worst_drawdown(s)
    assert out == {"value": -0.5, "peak": s.index[1], "trough": s.index[3], "end": s.index[4]}
    assert equity.worst_drawdown(s[:4])["end"] is None                # not recovered yet
    assert equity.worst_drawdown(levels(1, 2, 3)) == {"value": 0, "peak": MONTHS[0], "trough": MONTHS[0], "end": None}


def test_performance_counts_from_the_right_dates():
    s = pd.Series(np.arange(100, 173, dtype=float), pd.date_range("2020-08-31", periods=73, freq="ME"))   # to 31 August 2026
    out = equity.performance(s, s.index[-1], monthly=True)
    assert list(out) == ["month", "ytd", "year", "three", "five"]
    assert out["month"] == pytest.approx(172 / 171 - 1) and out["ytd"] == pytest.approx(172 / 164 - 1)      # 31 December is 8 months back
    assert out["year"] == pytest.approx(172 / 160 - 1) and out["three"] == pytest.approx((172 / 136) ** (1 / 3) - 1)
    # February is short: a month before 28 February is 31 January, not 28 January and so December's value.
    assert equity.performance(s[:"2026-02-28"], pd.Timestamp("2026-02-28"), True)["month"] == pytest.approx(166 / 165 - 1)
    assert equity.performance(s[-3:], s.index[-1], True)["year"] is None    # too short a history gives no number


def test_daily_performance_uses_the_last_trading_day_before_each_date():
    days = pd.bdate_range("2025-12-29", "2026-02-02")
    s = pd.Series(np.arange(1.0, len(days) + 1), days)                # 31 December 2025 is the third business day
    out = equity.performance(s, days[-1], monthly=False)
    assert out["day"] == pytest.approx(26 / 25 - 1) and out["ytd"] == pytest.approx(26 / 3 - 1)
    assert out["month"] == pytest.approx(26 / 5 - 1)                  # 2 January, a Friday


def test_weeks_are_never_cut_short():
    days = pd.bdate_range("2026-01-05", "2026-02-04")                 # ends on a Wednesday
    out = equity.weekly(pd.DataFrame({"A": np.arange(len(days), dtype=float)}, days), days[-1])
    assert set(out.index.day_name()) == {"Wednesday"} and out.index[0] == pd.Timestamp("2026-01-07")
    assert out["A"].diff().dropna().tolist() == [5] * 4


def test_local_currency_return_removes_the_currency():
    usd = pd.DataFrame({"A": [100.0, 99.0], "B": [100.0, 110.0]}, MONTHS[:2])
    fx = pd.DataFrame({"A": [10.0, 11.0], "B": [2.0, 2.0]}, MONTHS[:2] - pd.Timedelta(days=1))
    assert equity.in_local_currency(usd, fx).index.tolist() == [MONTHS[0]]    # no rate yet for the last level, so it is left out
    fx.index = MONTHS[:2]
    out = equity.in_local_currency(usd, fx).pct_change().iloc[-1]
    # The dollar bought 10% more of currency A, so -1% in dollars was 0.99 x 1.1 - 1 = +8.9% in local money.
    assert out["A"] == pytest.approx(0.089) and out["B"] == pytest.approx(0.10)


def test_cash_earns_the_yield_known_at_the_start():
    out = equity.cash_returns(pd.Series([6.0, 12.0], [MONTHS[0], MONTHS[1]]), MONTHS[:3], 12)
    assert np.isnan(out.iloc[0]) and out.iloc[1:].tolist() == pytest.approx([0.005, 0.01])


def test_correlations():
    up, down = [0.01, 0.02, 0.03, 0.01], [-0.01, -0.02, -0.03, -0.01]
    r = pd.DataFrame({"A": up, "B": down, "C": up}, MONTHS[:4])
    m = equity.correlations(r, minimum=3)
    assert m.loc["A", "B"] == pytest.approx(-1) and m.loc["A", "C"] == pytest.approx(1)
    assert equity.average_correlation(m) == pytest.approx(-1 / 3)     # pairs AB -1, AC +1, BC -1
    assert equity.average_correlation(equity.correlations(r)) is None
    rolled = equity.rolling_correlations(r, 3)
    assert set(rolled) == {("A", "B"), ("A", "C"), ("B", "C")} and rolled["A", "B"].round(6).tolist()[2:] == [-1, -1]
    assert rolled["A", "B"][:2].isna().all()


def test_risk_needs_a_complete_window_and_enough_returns_for_the_tail():
    rng = np.random.default_rng(2)
    dates = pd.date_range("2020-12-31", periods=61, freq="ME")
    s = pd.Series(100 * np.cumprod(np.r_[1, 1 + rng.normal(0.01, 0.05, 60)]), dates)
    cash = pd.Series(0.0, dates)
    out = equity.risk(s, s, cash, equity.MONTHLY)
    assert out["beta"] == pytest.approx(1) and out["n"] == 60 and out["tail"] == 3
    assert out["return"] == pytest.approx((s.iloc[-1] / s.iloc[0]) ** (1 / 5) - 1) and out["cvar"] >= out["var"]
    short = equity.risk(s[-37:], s[-37:], cash, equity.MONTHLY)
    assert short["var"] is None and short["cvar"] is None and short["volatility"] > 0
    holed = s.copy()
    holed.iloc[30] = np.nan
    assert equity.risk(holed, s, cash, equity.MONTHLY) is None


def test_tracking_error_by_hand():
    """Half and half against all in A, when A and B always move in opposite directions by 1%: the difference in weights is -50% and +50%,
    so the difference in return is always 1% the other way, and its volatility is that of A."""
    a = pd.Series([0.01, -0.01] * 20)
    r = pd.DataFrame({"A": a, "B": -a, "C": np.nan})
    got = equity.tracking(pd.Series({"A": 20.0, "B": 20.0, "C": 60.0}), pd.Series({"A": 90.0, "C": 10.0}), r, 12)
    assert got == pytest.approx(equity.volatility(a, 12))
    assert equity.tracking(pd.Series({"A": 3.0, "B": 1.0}), pd.Series({"A": 75.0, "B": 25.0}), r, 12) == pytest.approx(0)
    assert equity.tracking(pd.Series({"C": 5.0}), pd.Series({"A": 1.0}), r, 12) is None


def test_portfolio_volatility_by_hand():
    """Two markets with 20% and 10% volatility a year and no correlation, 60% and 40% of the money:
    variance = 0.36 x 0.04 + 0.16 x 0.01 = 0.016, so 12.65%. The first market supplies 0.0144 of it, 90%."""
    n = 40
    a = np.tile([1, 1, -1, -1], n // 4) / np.sqrt(n / (n - 1))
    b = np.tile([1, -1, 1, -1], n // 4) / np.sqrt(n / (n - 1))
    r = pd.DataFrame({"A": a * 0.2 / np.sqrt(12), "B": b * 0.1 / np.sqrt(12), "C": np.nan})
    out = equity.portfolio_risk(pd.Series({"A": 30.0, "B": 20.0, "C": 50.0, "D": 0.0}), r, 12)
    assert out["volatility"] == pytest.approx(np.sqrt(0.016)) and out["parts"] == pytest.approx({"A": 0.9, "B": 0.1})
    assert out["undiversified"] == pytest.approx(0.6 * 0.2 + 0.4 * 0.1) and out["covered"] == pytest.approx(0.5)
    assert out["volatility"] == pytest.approx(out["returns"].std() * np.sqrt(12))      # the same from the mix itself
    assert equity.portfolio_risk(pd.Series({"C": 100.0}), r, 12) is None and equity.portfolio_risk(pd.Series({"A": 1.0}), r[:35], 12) is None


def test_the_worked_examples_in_the_methodology():
    """RISK_METHODOLOGY.md works these numbers out by hand. They have to be what the code gives."""
    own, broad = (pd.Series(x) / 100 for x in ([4, -2, 1, -5, 3], [2, -1, 1, -3, 2]))
    path = pd.concat([pd.Series([1.0]), (1 + own).cumprod()], ignore_index=True)
    # Two series with a deviation of exactly 1 and no correlation, turned into returns of 30% and 20% a year with a correlation of 0.5.
    n = 40
    a, b = (np.tile(pattern, n // 4) * np.sqrt((n - 1) / n) for pattern in ([1, -1, 1, -1], [1, 1, -1, -1]))
    mix = equity.portfolio_risk(pd.Series({"A": 60.0, "B": 40.0}), pd.DataFrame({"A": 0.3 * a, "B": 0.2 * (0.5 * a + np.sqrt(0.75) * b)}), 1)
    got = [f"{(path.iloc[-1] - 1) * 100:+.2f}%", f"{equity.volatility(own, 12) * 100:.1f}%", f"{equity.worst_drawdown(path)['value'] * 100:.1f}%",
           f"{equity.beta(own, broad):.2f}", f"{own.corr(broad):.2f}", f"{equity.sharpe(own, pd.Series([0.003] * 5), 12):.2f}",
           f"{mix['volatility'] * 100:.1f}%", f"{mix['parts']['A'] * 100:.1f}%"]
    assert got == ["+0.73%", "12.8%", "-6.0%", "1.69", "0.99", "-0.09", "23.1%", "74.4%"] and mix["undiversified"] == pytest.approx(0.26)
    text = (config.ROOT / "RISK_METHODOLOGY.md").read_text(encoding="utf-8").replace("−", "-")
    assert all(f"**{x}**" in text for x in got)
