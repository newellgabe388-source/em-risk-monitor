from app.facts import change, number


def test_numbers_round_like_the_browser():
    assert [number(8.35), number(-0.385, 2), number(34.5, 0), number(-0.04), number(1234.56)] == ["8.4", "-0.39", "35", "0.0", "1,234.6"]


def test_change_uses_the_exact_figure_when_given():
    assert "rose by 12.8 points" in change(49.8, 37.1, 12.8) and "rose by 12.7 points" in change(49.8, 37.1)
    assert "also 5.0" in change(5, 5) and "no comparable" in change(5, None)
