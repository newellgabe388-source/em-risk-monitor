import time

import pandas as pd
import pytest

from app.facts import change, number
from app.service import local_day


def test_numbers_round_like_the_browser():
    assert [number(8.35), number(-0.385, 2), number(34.5, 0), number(-0.04), number(1234.56)] == ["8.4", "-0.39", "35", "0.0", "1,234.6"]


def test_change_uses_the_exact_figure_when_given():
    assert "rose by 12.8 points" in change(49.8, 37.1, 12.8) and "rose by 12.7 points" in change(49.8, 37.1)
    assert "also 5.0" in change(5, 5) and "no comparable" in change(5, None)


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="this system cannot change its time zone")
@pytest.mark.parametrize("zone, day", [("America/Los_Angeles", "2026-12-23"), ("UTC", "2026-12-24"), ("Asia/Tokyo", "2026-12-24")])
def test_headlines_are_dated_by_the_clock_that_dates_the_scores(monkeypatch, zone, day):
    """At 03:28 UTC on December 24 it is still the evening of the 23rd in Los Angeles."""
    with monkeypatch.context() as m:
        m.setenv("TZ", zone)
        time.tzset()
        assert local_day("2026-12-24T03:28:00Z") == local_day(pd.Timestamp("2026-12-24 03:28")) == day
    time.tzset()
