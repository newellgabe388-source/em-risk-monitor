"""CalPERS' published list: reading it, matching it, and what is worked out from it. Companies here are made up unless a test says otherwise."""
import copy

import pandas as pd
import pytest
import yaml

from app import calpers, config, mixes, summary
from app import calpers_import as imp
from app.config import Listing, Place, Scheme

KNOWN = {"CN": "CHN", "TW": "TWN", "HK": "HKG", "JP": "JPN", "BR": "BRA"}
FUNDS = {"ONE": {"country": "CHN"}, "EM": {"emerging": True}, "WORLD": {}}
MONEY = {"HKD": "CHN", "TWD": "TWN", "BRL": "BRA"}


# ---- reading the list ------------------------------------------------------------------------

def word(text, x0, x1, line):
    return {"text": text, "x0": x0, "x1": x1, "bottom": line * 12}


HEAD = [word("Shares", 300, 330, 1), word("Book", 360, 378, 1), word("Value", 380, 400, 1), word("Market", 430, 448, 1), word("Value", 450, 470, 1)]


def test_a_line_is_read_by_the_position_of_its_columns():
    rows, total = imp.read_page(HEAD + [
        word("7", 40, 45, 2), word("ALPHA", 48, 90, 2), word("1", 298, 301, 2), word("234,567", 304, 330, 2), word("900", 385, 400, 2), word("1,000", 448, 470, 2),
        word("BETA", 40, 70, 3), word("500", 315, 330, 3), word("80", 390, 400, 3), word("(20)", 455, 470, 3),
        word("TOTAL", 40, 70, 4), word("980", 385, 400, 4), word("980", 455, 470, 4), word("158", 300, 312, 9)], "equity", 158)
    # The first digit stands a little apart from the rest, a number can be part of a name, and the last line is the page number.
    assert rows == [imp.Security("equity", 158, "7 ALPHA", 1234567, 1000), imp.Security("equity", 158, "BETA", 500, -20)] and total == 980
    assert rows[0].price == pytest.approx(1000 / 1234567) and rows[1].price is None
    with pytest.raises(ValueError, match="page 9: cannot read the line 'GAMMA 5'"):
        imp.read_page(HEAD + [word("GAMMA", 40, 80, 2), word("5", 325, 330, 2)], "equity", 9)


def test_the_list_must_add_up_to_the_printed_total():
    rows, part = [imp.Security("equity", 1, n, 1, v) for n, v in (("A", 60), ("B", 41), ("C", 5))], {"name": "Shares", "total": 105}
    imp.check_total(rows, 105, part)                                  # 106: each line may be off by half a dollar
    for printed, expected in ((105, 104), (None, 105)):
        with pytest.raises(ValueError, match="add up to 106"):
            imp.check_total(rows, printed, part | {"total": expected})
    with pytest.raises(ValueError, match="add up to 101"):
        imp.check_total(rows[:2], 105, part)


# ---- names -----------------------------------------------------------------------------------

def test_names_are_reduced_to_the_words_that_tell_companies_apart():
    assert imp.split("B+M Value") == imp.split("B&M Value") == ["BM", "VALUE"]
    assert imp.split("S F HOLDING CO") == ["SF", "HOLDING", "CO"] and imp.split("L OREAL") == imp.split("L'Oréal") == ["LOREAL"]
    assert imp.words("Alpha Cement Corp") == ("ALPHA", "CEMENT") and imp.words("Alpha Natl Mfg PLC, ADR") == ("ALPHA", "NATIONAL", "MANUFACTURING")
    assert imp.words("Public Bank Bhd") == ("PUBLIC", "BANK") and imp.words("Alpha Public Co Ltd") == ("ALPHA",)
    assert imp.words("The Group Ltd") == ("THE", "GROUP", "LTD")      # better than nothing
    # The list turns some names around, adds the share class and cuts at about 28 characters.
    assert imp.listed_words("ALPHA (J) PLC") == imp.words("J Alpha PLC") and imp.listed_words("ALPHA GOLD CO LTD A") == ("ALPHA", "GOLD")
    assert imp.listed_words("ALPHA PHARMACEUTICALS HOLD") == ("ALPHA", "PHARMACEUTICALS") and imp.listed_words("ALPHA HOLD") == ("ALPHA", "HOLD")


def test_agreement_of_two_names():
    assert imp.alike("ELEC", "ELECTRONICS") and imp.alike("CHEMICAL", "CHEMISTRY") and not imp.alike("CO", "COAL") and not imp.alike("BANK", "BEAR")
    assert imp.agreement(("ALPHA", "BANK"), ("ALPHA", "INSURANCE")) == 0.5     # exactly half needs the first word
    assert imp.agreement(("BETA", "BANK"), ("ALPHA", "BANK")) == 0 and imp.agreement(("BETA", "BIG", "BANK"), ("ALPHA", "BIG", "BANK")) == pytest.approx(2 / 3)
    assert imp.same_name(("ALPHA", "BANK"), ("ALPHA", "BANK"), False) and not imp.same_name(("ALPHA",), ("ALPHA", "BANK"), False)
    assert imp.same_name(("ALPHA", "PHARMA"), ("ALPHA", "PHARMACEUTICAL", "CHINA"), True)
    assert not imp.same_name(("ALPHA", "PHARMA"), ("ALPHA", "PHARMACEUTICAL"), False)


# ---- matching --------------------------------------------------------------------------------

def filed(fund, name, price, code="CN", currency="CNY", isin=None, value=100.0):
    return imp.Filed(fund, name, isin or f"{fund} {name}", code, currency, price, value, imp.words(name))


def listed(name, price, shares=1_000_000):
    return imp.Security("equity", 1, name, shares, round(price * shares))


def test_a_security_is_matched_by_price_and_name_and_otherwise_only_by_its_whole_name():
    book = imp.Catalogue([filed("ONE", "Alpha Bank Co Ltd", 10), filed("ONE", "Beta Motor Co Ltd", 10), filed("EM", "Gamma Steel Corp", 5),
                          filed("EM", "Delta Food", 7), filed("WORLD", "Delta Foods", 8)], same_day={"ONE"})
    how = lambda *a, **k: (m := book.find(listed(*a), **k)) and (m[0], m[1].name)
    assert how("BETA MTR CO", 10) == ("price and name", "Beta Motor Co Ltd")          # two companies cost the same
    assert how("ALPHA BANK CO LTD", 11) == ("name", "Alpha Bank Co Ltd")
    assert how("ALPHA MOTOR CO LTD", 11) is None and how("SIGMA CO", 10) is None       # neither half a name nor a price alone is enough
    assert how("GAMMA STEEL", 5) == ("name", "Gamma Steel Corp")                       # that fund did not report on the same day
    assert how("DELTA FOOD", 1) == ("name", "Delta Food") and how("OLD NAME", 5, name="Gamma Steel") == ("name", "Gamma Steel Corp")


def test_the_country_comes_from_the_funds_in_a_fixed_order():
    of = lambda *records: imp.country(list(records), FUNDS, MONEY, KNOWN)
    assert of(filed("ONE", "A", 1, "KY", "HKD")) == "CHN"                              # every share in a one-country fund
    assert of(filed("EM", "A", 1, "KY", "TWD")) == "TWN"                               # where it trades says more than where it is registered
    assert of(filed("EM", "A", 1, "US", "USD")) is None and of(filed("EM", "A", 1, "BR", "USD")) == "BRA"
    assert of(filed("WORLD", "A", 1, "BM", "HKD")) == "HKG" and of(filed("WORLD", "A", 1, "JP", "JPY")) == "JPN"
    assert of(filed("WORLD", "A", 1, "LU", "EUR")) == config.DEVELOPED
    # Receipts in New York: the same company's other shares settle it, unless they disagree.
    receipts, local = filed("EM", "Alpha", 1, "US", "USD"), filed("EM", "Alpha", 2, "KY", "HKD", isin="X2")
    assert imp.place(receipts, imp.Catalogue([receipts, local], set()), FUNDS, MONEY, KNOWN) == "CHN"
    other = filed("EM", "Alpha", 3, "BM", "TWD", isin="X3")
    assert imp.place(receipts, imp.Catalogue([receipts, local, other], set()), FUNDS, MONEY, KNOWN) is None


def test_industries_are_read_from_both_kinds_of_report():
    cell = lambda *c: "<tr>" + "".join(f"<td>{x}</td>" for x in c) + "</tr>"
    page = cell("Alpha Co. Ltd.", "Banks", "1,000", "$ 5,000") + cell("a,b", "Beta Corp. (a)", "Software", "10", "20") + cell("Gamma", "Unknown", "1", "2")
    assert imp.industries(page, "column", {"Banks", "Software"}) == {("ALPHA",): {"Banks": 1}, ("BETA",): {"Software": 1}}
    page = (cell("Banks &mdash; 12.3%") + cell("Alpha Co., Class A", "1,000", "5,000") + cell("Taiwan &#8212; 9.0%") + cell("Beta Corp.", "10", "20")
            + cell("Software (continued)") + cell("Beta Corp.", "10", "20"))
    assert imp.industries(page, "heading", {"Banks", "Software"}) == {("ALPHA",): {"Banks": 1}, ("BETA",): {"Software": 1}}
    assert imp.usual({("A",): {"Banks": 1, "Software": 3}}, ("A",)) == "Software" and imp.usual({}, ("A",)) == ""


def test_decisions_by_hand_come_first_and_what_is_unmatched_stays_empty():
    book = imp.Catalogue([filed("ONE", "Alpha Bank", 10), filed("WORLD", "Beta Corp", 20, "LU", "EUR")], {"ONE", "WORLD"})
    rules = {"funds": FUNDS, "currencies": MONEY, "sectors": {"Finance": ["Banks"]}, "renamed": {},
             "by_hand": {"BETA CORP": {"country": "BRA"}, "GAMMA CORP": {"country": ""}}}
    rows = imp.assign([listed("ALPHA BANK", 10), listed("BETA CORP", 20), listed("GAMMA CORP", 30), listed("DELTA CORP", 40)], book,
                      {("ALPHA", "BANK"): {"Banks": 1}}, rules, KNOWN)
    assert [(r["country"], r["sector"], r["company"], r["match"]) for r in rows] == [
        ("CHN", "Finance", "Alpha Bank", "price and name"), ("BRA", "", "Beta Corp", "by hand"), ("", "", "", "by hand"), ("", "", "", "")]


def test_countries_are_compared_with_the_totals_by_currency_without_receipts():
    book = imp.Catalogue([filed("ONE", "Alpha Bank", 10), filed("EM", "Beta Chips", 20, "TW", "TWD"), filed("EM", "Gamma Oil", 30, "BR", "USD")], {"ONE", "EM"})
    rows = imp.assign([listed("BETA CHIPS", 20), listed("BETA CHIPS SP ADR", 99), listed("GAMMA OIL", 30)], book, {},
                      {"funds": FUNDS, "currencies": MONEY, "sectors": {}, "renamed": {}, "by_hand": {}}, KNOWN)
    assert [(r["country"], r["dollars"]) for r in rows] == [("TWN", False), ("TWN", True), ("BRA", True)]
    rows = [{"country": "BRA", "value": 90_000, "dollars": False}, {"country": "BRA", "value": 50_000, "dollars": True},
            {"country": "TWN", "value": 204_000, "dollars": False}]
    assert imp.by_currency(rows, {"BRL": 100, "TWD": 200}, MONEY) == pytest.approx({"BRL": -10, "TWD": 2})     # thousands against dollars


def test_the_index_fund_is_split_by_the_same_rules():
    held = [filed("EM", "Alpha Bank Ltd", 1, "KY", "HKD", value=60), filed("EM", "Beta Chips", 1, "TW", "TWD", value=39.95),
            filed("EM", "Tiny", 1, "US", "USD", value=0.05)]
    rules = {"funds": FUNDS, "currencies": MONEY, "sectors": {"Finance": ["Banks"]}}
    rows = imp.fund_split(held, [{"company": "Alpha Bank Co", "value": 5}], imp.Catalogue(held, set()), {("ALPHA", "BANK"): {"Banks": 1}}, rules, KNOWN)
    got = {by: {r["name"]: r["weight"] for r in rows if r["by"] == by} for by in ("country", "sector", "company")}
    assert got == {"country": {"CHN": 60, "TWN": 39.95, "": 0.05}, "sector": {"Finance": 60, "": 40},
                   "company": {"Alpha Bank Co": 60, "Beta Chips": 39.95}}              # CalPERS' spelling, and no company below 0.1%


# ---- the files in calpers/ -------------------------------------------------------------------

@pytest.fixture
def parts():
    folder = config.ROOT / "calpers"
    raw, rules = (yaml.safe_load((folder / f"{n}.yaml").read_text(encoding="utf-8")) for n in ("disclosures", "mapping"))
    return {"raw": copy.deepcopy(raw), "rules": rules, "holdings": config.calpers()["holdings"].copy(), "fund": config.calpers()["fund"],
            "codes": {p.iso3 for p in config.places().values()}, "schemes": set(config.classifications())}


def test_the_published_figures_are_checked_against_the_printed_totals(parts):
    config.parse_calpers(**parts)
    wrong = lambda message: pytest.raises(ValueError, match=message)
    parts["raw"]["currencies"]["equity"]["TWD"] += 1
    with wrong("equity by currency add up to"):
        config.parse_calpers(**parts)
    parts["raw"]["currencies"]["equity"]["TWD"] -= 1
    parts["holdings"].loc[0, "value"] += 10_000
    with wrong("CalPERS prints 80,593,566,043"):
        config.parse_calpers(**parts)
    parts["holdings"].loc[0, "value"] -= 10_000
    parts["holdings"].loc[0, "country"] = "XXX"
    with wrong("not in places.yaml: XXX"):
        config.parse_calpers(**parts)
    parts["holdings"].loc[0, "country"] = ""
    parts["raw"]["portfolios"]["document"] = "gone"
    with wrong("no such document: gone"):
        config.parse_calpers(**parts)


def test_the_four_portfolios_are_the_published_ones():
    """Copied from the report for December 31, 2025. Together about $13.92 billion."""
    rows = config.calpers()["portfolios"]["rows"]
    assert [(r["name"], r["value"]) for r in rows] == [("CalPERS Emerging Market", 7618.7), ("CalPERS Emerging Markets Enhanced", 3591.5),
                                                       ("CCL Emerging Markets", 1384.6), ("Lazard Emerging Markets", 1326.2)]
    assert sum(r["value"] for r in rows) == pytest.approx(13921.0)


def test_every_hand_decision_is_used_and_gives_its_reason_for_an_emerging_market(parts):
    held = parts["holdings"]
    for name, entry in parts["rules"]["by_hand"].items():
        assert set(held[held["name"] == name]["country"]) == {entry["country"]}, name
        emerging = any(s.emerging(entry["country"]) for s in config.classifications().values())
        assert not emerging or entry.get("why"), name
    assert set(held["match"]) == {"price and name", "name", "by hand", ""}


# ---- what is worked out ----------------------------------------------------------------------

HELD = pd.DataFrame([("Alpha", "ALPHA A", 40e6, "CHN", "Finance", "name"), ("Alpha", "ALPHA H", 20e6, "CHN", "Finance", "price and name"),
                     ("Beta", "BETA", 36e6, "TWN", "Chips", "price and name"), ("", "GAMMA", 3e6, "BRA", "", "by hand"),
                     ("", "DELTA", 1e6, "ZAF", "", "")], columns=["company", "name", "value", "country", "sector", "match"])
FUND = pd.DataFrame([("country", "CHN", 50.0), ("country", "TWN", 30.0), ("country", "BRA", 12.0), ("country", "KWT", 8.0), ("sector", "Chips", 25.0),
                     ("sector", "", 10.0)], columns=["by", "name", "weight"])


def test_split_beside_the_index_fund():
    rows = calpers.split(HELD, "country", FUND, least=5)
    assert [(r["name"], r["value"], r["share"], r["fund"]) for r in rows] == [
        ("CHN", 60, pytest.approx(60), 50), ("TWN", 36, pytest.approx(36), 30), ("other", pytest.approx(4), pytest.approx(4), 20)]
    assert rows[-1]["names"] == ["BRA", "KWT", "ZAF"]                  # small ones, and one that only the fund holds, largest in the fund first
    rows = calpers.split(HELD, "sector", FUND)
    assert [(r["name"], r["fund"]) for r in rows] == [("Finance", None), ("Chips", 25), ("", 10)]


def test_concentration_counts_companies_not_lines():
    out = calpers.concentration(HELD)
    # Shares 60, 36, 3 and 1%: 1 / (0.36 + 0.1296 + 0.0009 + 0.0001) = 2.04
    assert out == {"companies": 4, "top": pytest.approx(100), "effective": pytest.approx(1 / 0.4906)}
    many = pd.DataFrame({"company": [f"C{k}" for k in range(20)], "name": "", "value": 1.0})
    assert calpers.concentration(many) == {"companies": 20, "top": pytest.approx(50), "effective": pytest.approx(20)}


def test_quality_separates_what_has_no_match_from_what_has_no_country():
    rows = pd.concat([HELD, pd.DataFrame([("", "SIGMA", 100e6, "", "", "by hand"), ("", "OMEGA", 1e6, "", "", "")], columns=HELD.columns)])
    out = {r["how"]: (r["securities"], r["value"], round(r["share"], 1)) for r in calpers.quality(rows)}
    assert out["no country"] == (1, 100, 49.8) and out["not matched"] == (2, 2, 1.0) and out["price and name"] == (2, 56, 27.9)


def test_currencies_after_forward_contracts():
    table = {"equity": {"AAA": 9000, "BBB": 5000, "CCC": 1000, "DDD": 500, "EUR": 7000}, "forwards": {"BBB": -2000, "DDD": 100, "EEE": -300}}
    out = calpers.currencies(table, {"AAA", "BBB", "CCC", "DDD", "EEE"}, most=2)
    assert out["rows"] == [{"names": ["AAA"], "shares": 9, "forwards": 0, "net": 9}, {"names": ["BBB"], "shares": 5, "forwards": -2, "net": 3},
                           {"names": ["CCC", "DDD", "EEE"], "shares": 1.5, "forwards": pytest.approx(-0.2), "net": pytest.approx(1.3)}]
    assert (out["total"]["shares"], out["total"]["net"]) == (15.5, pytest.approx(13.3))


# ---- the three modes -------------------------------------------------------------------------

def covered():
    return [c for c in config.countries() if c.iso3 in ("CHN", "TWN")]


PLACES = {"CHN": Place("CHN", "China"), "TWN": Place("TWN", "Taiwan"), "KWT": Place("KWT", "Kuwait"), "KOR": Place("KOR", "South Korea")}


def test_markets_outside_the_monitor_follow_the_covered_ones():
    places, w = mixes.arrange({"KWT": 5, "CHN": 60, "??": 2, "QQQ": 1}, covered(), PLACES)
    assert [p.iso3 for p in places] == ["CHN", "TWN", "KWT", ""] and w.tolist() == [60, 0, 5, 3]
    assert places[-1] is mixes.OTHER and mixes.arrange({"CHN": 1}, covered(), PLACES)[1].tolist() == [1, 0]


def disclosure():
    holdings = pd.DataFrame([("ALPHA", 30e6, "CHN"), ("BETA", 10e6, "TWN"), ("GAMMA", 10e6, "KWT"), ("DELTA", 40e6, "KOR"), ("ACME INC", 10e6, "")],
                            columns=["name", "value", "country"])
    paper = lambda name: {"title": name, "url": f"https://example.test/{name}"}
    return {"holdings": holdings, "documents": {"list": paper("Report"), "total": paper("Accounts"), "four": paper("Letter")},
            "list": {"as_of": "2025-06-30", "document": "list", "parts": [{"pages": [10, 20]}, {"pages": [25, 30]}]},
            "public_equity": [{"as_of": "2025-06-30", "value": 1000.0, "document": "total", "page": 5}],
            "portfolios": {"as_of": "2025-12-31", "rows": [{"value": 1500.0}, {"value": 500.0}]}}


def scheme(name, *emerging):
    return Scheme(name.lower(), name, name, "", "", "", "", {c: Listing("Emerging", True, None, None, None) for c in emerging})


def test_disclosed_shares_are_in_percent_of_all_public_equity():
    m = mixes.disclosed(disclosure(), scheme("One", "CHN", "TWN", "KWT"), scheme("Two", "CHN", "TWN", "KWT", "KOR"), covered(), PLACES,
                        pd.Timestamp("2026-12-24"))
    assert [p.iso3 for p in m.places] == ["CHN", "TWN", "KWT"] and m.weights.tolist() == pytest.approx([3, 1, 1])     # 30, 10 and 10 of 1,000 million
    assert m.fund_bn == 1 and m.whole == "all public equity" and m.shares
    b = m.basis
    assert b["status"] == "Actual holdings, published by CalPERS" and b["as_of"] == "2025-06-30" and b["pages"] == "10 to 30" and b["source"] == "Report"
    assert "18 months old" in b["assumptions"][0] and "Two's list would add South Korea ($40 million)" in b["assumptions"][2]
    assert "$10 million, 10.0% of the whole" in b["limits"][0] and "Acme Inc" in b["limits"][0]


def test_the_index_fund_is_called_an_estimate_and_has_the_published_size_unless_one_is_given():
    args = {"CHN": 60.0, "TWN": 39.0, "other": 1.0}, {"date": "2026-10-31", "url": "https://example.test/f"}, "Fund (F)", disclosure()
    m = mixes.index_fund(*args, None, covered(), PLACES)
    assert m.fund_bn == 2 and m.weights.tolist() == [60, 39, 1] and m.places[-1] is mixes.OTHER
    assert m.basis["status"] == "Estimate, not CalPERS' holdings" and m.basis["as_of"] == "2026-10-31"
    assert "$2.00 billion is what CalPERS' four" in m.basis["size"] and "1.0% of the fund" in m.basis["limits"][0]
    assert mixes.index_fund(*args, 5.0, covered(), PLACES).fund_bn == 5


def test_own_mix_is_called_hypothetical():
    m = mixes.own({"TWN": 5.0}, None, covered())
    assert m.weights.tolist() == [0, 5] and m.basis["status"] == "Hypothetical" and m.basis["source"] is None and not m.shares


def test_texts_about_the_disclosed_shares():
    part = lambda label, share: {"label": label, "share": share}
    assert summary.disclosed(20263.7, 8.98, "2025-06-30", [part("Alpha", 35.2), part("Beta", 21.6), part("Gamma", 18.4), part("Delta", 5)]) == (
        "On June 30, 2025 CalPERS held $20.26 billion of emerging market shares, 9.0% of its public equity. Alpha, Beta and Gamma made up 75% of them.")
    countries = [part("Alpha", 35.2), part("Beta", 21.6), part("Gamma", 18.4)]
    sectors = [{"name": "Banks", "share": 30.2, "fund": 21.0}, {"name": "Semiconductors", "share": 11.7, "fund": 12.2}]
    tests = [{"name": "Small", "impact": -0.5, "usd_m": -500.0}, {"name": "Large", "impact": -2.23, "usd_m": -5039.5}, {"name": "None", "impact": None, "usd_m": None}]
    out = summary.sources_of_risk(countries, {"name": "Chip Co", "share": 9.32, "value": 1888.7}, sectors,
                                  {"name": "Alpha", "part": 0.546, "money": 0.373, "months": 60}, tests, "all public equity",
                                  {"shares": 20000.0, "forwards": -160.0}, "2026-06-30")
    assert [(r["value"], r["text"]) for r in out] == [
        ("35%", "Alpha. With Beta and Gamma it is 75% of these shares."),
        ("9.3%", "Chip Co, worth $1.89 billion. A 10% fall of its price costs $189 million."),
        ("30%", "Banks, against 21% of the index fund. Semiconductors are 12%."),
        ("55%", "Alpha, with 37% of the money. Measured over 60 months."),
        ("$5.04 billion", "“Large”: 2.2% of all public equity. A test is not a forecast."),
        ("99%", "On June 30, 2026 forward contracts covered 0.8% of the shares in emerging market currencies.")]
    assert len(summary.sources_of_risk(countries, {"name": "Chip Co", "share": 9, "value": 1}, sectors, None, [], "", {"shares": 1.0, "forwards": 0.0}, "2026-06-30")) == 4
