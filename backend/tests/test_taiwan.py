"""Taiwan: the national sources that fill what the World Bank, the BIS and the ECB leave out.

The samples have the layout of the real files. Their figures are made up."""
import io
import json
import zipfile
from datetime import date

import numpy as np
import pandas as pd
import pytest

from app import derive, monitor, spotlight
from app.config import countries, places
from app.providers import CONTEXT, PROVIDERS, cbc, dgbas, ecb, mof, twse
from app.providers.base import frame

TODAY = date(2026, 12, 10)


def test_every_provider_named_for_a_market_exists():
    names = {p.__name__.rsplit(".", 1)[-1] for p in PROVIDERS}
    assert {v for c in countries() for v in c.sources.values()} <= names | {"none"}
    assert not {cbc.NAME, dgbas.NAME} & CONTEXT and {mof.NAME, twse.NAME} <= CONTEXT       # which of them feed the score


# ---- central bank ----------------------------------------------------------------------------

def test_reserves_and_a_month_that_lost_its_zero():
    body = "日期,金額\n2026.1,596.5\n2026.01,604\n".encode("utf-8-sig")
    assert cbc.reserves(body, TODAY) == [("reserves_usd", date(2026, 10, 31), 596.5e9), ("reserves_usd", date(2026, 1, 31), 604e9)]


def test_exchange_rate_keeps_recent_days_with_a_price():
    body = "日期,NTD/USD\n20200102,30.1\n20261208,31.5\n20261209,0\n20261211,31\n".encode()
    assert cbc.rate(body, TODAY) == [("ecb_fx_usd", date(2026, 12, 8), 31.5)]


def test_policy_rate_after_the_last_month_of_the_file_comes_from_the_list_of_changes():
    monthly = lambda last: json.dumps({"data": {"structure": {"Table1": [{"data": "Discount rate"}]},
                                                "dataSets": [["2003M12", "9"], ["2026M08", "2.00"], ["2026M09", last], ["2026M10", "-"]]}}).encode()
    row = lambda day, v: f'<td data-th="EFFECTIVE DATE OF CHANGE"><span>{day}</span></td> <td data-th="DISCOUNT"><span>{v}</span></td>'
    page = (row("2026/11/6", "2.125") + row("2024/3/22", "2.000")).encode()
    assert [(d, v) for _, d, v in cbc.policy(monthly("2.00"), page, TODAY)] == [
        (date(2026, 8, 31), 2), (date(2026, 9, 30), 2), (date(2026, 10, 31), 2), (date(2026, 11, 30), 2.125)]     # December is not over
    with pytest.raises(ValueError, match="disagree"):
        cbc.policy(monthly("1.75"), page, TODAY)


def test_balance_of_payments():
    heads = ["期間", "經常帳-商品：收入（出口）", "經常帳-商品：支出（進口）", "經常帳-服務：收入（出口）", "經常帳-服務：支出（進口）", "經常帳-初次所得：收入", "經常帳-初次所得：支出"]
    body = (",".join(heads) + "\n2025,500,400,60,50,45,15\n").encode("utf-8-sig")
    assert cbc.balance(body, TODAY) == [("exports_usd", date(2025, 12, 31), 560e6), ("imports_income_usd", date(2025, 12, 31), 465e6),
                                        ("primary_income_usd", date(2025, 12, 31), 30e6)]


def workbook(rows: dict[str, str]) -> bytes:
    """The parts of an .xlsx file that the reader needs. Text is kept in a list of its own, numbers are in the sheet."""
    texts = [v for v in rows.values() if not v.replace(".", "").isdigit()]
    cell = lambda k, v: f'<c r="{k}" t="s"><v>{texts.index(v)}</v></c>' if v in texts else f'<c r="{k}"><v>{v}</v></c>'
    space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<sst {space}>" + "".join(f"<si><t>{t}</t></si>" for t in texts) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {space}><sheetData><row>" + "".join(cell(*x) for x in rows.items()) + "</row></sheetData></worksheet>")
    return out.getvalue()


def test_external_debt_finds_its_columns_by_their_headings():
    heads = {"A2": "In millions of US dollars", "C5": "Long-term", "E4": "Total external debt", "D5": "Short-term"}
    book = {**heads, "A10": "2024", "C10": "20", "D10": "180", "E10": "200", "A11": "2025", "C11": "30", "D11": "210", "E11": "241"}
    assert cbc.debt(workbook(book), TODAY) == [("external_debt_usd", date(2024, 12, 31), 200e6), ("short_term_debt_usd", date(2024, 12, 31), 180e6),
                                               ("external_debt_usd", date(2025, 12, 31), 241e6), ("short_term_debt_usd", date(2025, 12, 31), 210e6)]
    for wrong, message in (({"E11": "260"}, "do not add up in 2025"), ({"A2": "In billions of US dollars"}, "unit has changed"), ({"C5": "Other"}, "unpack")):
        with pytest.raises(ValueError, match=message):
            cbc.debt(workbook(book | wrong), TODAY)


# ---- statistics bureau, finance ministry, stock exchange --------------------------------------

def test_inflation_from_the_price_index():
    months = [f"2025-M{m:02}" for m in range(1, 13)] + ["2026-M01", "2026-M02"]
    index = [100, 101, *[102] * 10, 102.5, 0]                          # February 2026 is not published yet
    body = lambda name: json.dumps({"data": {
        "structure": {"dimensions": {"series": [{"values": [{"name": name}]}], "observation": [{"values": [{"id": m} for m in months]}]}},
        "dataSets": [{"series": {"0:0": {"observations": {str(k): [v] for k, v in enumerate(index)}}}}]}})
    assert dgbas.parse(body("總指數")) == [(date(2026, 1, 31), 2.5)]
    with pytest.raises(ValueError):
        dgbas.parse(body("食物類"))                                      # food only


def test_years_that_count_from_1912():
    assert mof.period("114年") == (date(2025, 12, 31), "A") and mof.period("115年 11月") == (date(2026, 11, 30), "M")
    assert mof.period("115年 (1~11月)") is None                          # not a full year
    assert twse.day("1151224") == date(2026, 12, 24)


def test_fuel_and_electronics_in_foreign_trade():
    trade = lambda kind, name: f'"按美元計算(千美元)/ {kind}/ {name}"'
    fuel = "3 礦物性燃料潤滑油及有關材料"
    body = "\n".join([",".join(['"期間"', *(trade(k, n) for k in ("出口", "進口") for n in ("總計", fuel))]), '"114年",1000,50,800,200', '"115年 (1~11月)",9,9,9,9'])
    got = {s: (d, v) for s, d, v, _, _ in mof.sections(body.encode("utf-8-sig"))}
    assert got == {"goods_exports": (date(2025, 12, 31), 1e6), "goods_imports": (date(2025, 12, 31), 8e5),
                   "fuel_export_share": (date(2025, 12, 31), 5), "fuel_import_share": (date(2025, 12, 31), 25)}
    heads = ["期間", *(f"按美元計算(百萬美元)/ {n}" for n in ("總計", "(1)電子零組件", "(4)資通與視聽產品"))]
    body = "\n".join([",".join(heads), "107年 12月,1,1,1", "115年 11月,60000,20000,25000", "115年,1,1,1"])
    assert [(s, d, v) for s, d, v, _, _ in mof.goods(body.encode("utf-8-sig"))] == [
        ("exports_month_usd", date(2026, 11, 30), 60e9), ("tech_exports_month_usd", date(2026, 11, 30), 45e9)]


def test_share_of_semiconductors_in_the_market():
    index = '日期,收盤指數\n1151223,"29,349.81"\n'.encode("utf-8-sig")
    assert twse.index(index, "收盤指數", "taiex") == [("taiex", date(2026, 12, 23), 29349.81, "index")]
    prices = "日期,證券代號,收盤價\n1151224,2330,\"1,000.00\"\n1151224,2303,50\n1151224,1101,40\n1151224,9999,--\n1151224,0050,80\n"
    issued = "公司代號,產業別,已發行普通股數或TDR原股發行股數\n2330,24,60\n2303,24,200\n1101,01,750\n9999,02,5\n"
    values, priced, listed = twse.concentration(prices.encode(), issued.encode())
    # 60,000 + 10,000 of 100,000. The fund 0050 is not a company, and 9999 was not traded.
    assert [(s, v) for s, _, v, _ in values] == [("chip_share", 70), ("tsmc_share", 60), ("tsmc_close", 1000)] and (priced, listed) == (3, 4)


# ---- in the risk score and beside it ---------------------------------------------------------

def test_ratios_follow_the_definitions_of_the_world_bank():
    end = "2025-12-31"
    row = lambda series, value, day=end: {"country": "TWN", "series": series, "obs_date": day, "value": value, "source": "DEMO", "source_series": series,
                                          "is_projection": False}
    made = derive.indicators(frame([row("reserves_usd", 600e9), row("reserves_usd", 1, "2026-03-31"), row("imports_income_usd", 480e9),
                                    row("external_debt_usd", 240e9), row("short_term_debt_usd", 210e9), row("gdp_usd", 900e9), row("primary_income_usd", 60e9)]), set())
    got = made.set_index("indicator")["value"].to_dict()
    # 600 / (480 / 12) = 15 months; 240 / (900 + 60) = 25% of national income; 210 / 600 = 35% of reserves.
    assert got == pytest.approx({"reserves_months": 15, "external_debt": 25, "short_term_debt": 35})
    assert set(made["obs_date"]) == {pd.Timestamp(end)} and made["source_series"].str.endswith("(calculated)").all()


def test_a_currency_from_another_source_keeps_to_the_same_days():
    days = pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03"])
    rows = lambda country, source, table: [{"country": country, "obs_date": d, "value": v, "source": source} for d, v in table.items()]
    table = pd.DataFrame(rows("BRA", "ECB", dict(zip(days, (5.0, 5.1, 5.2)))) + rows("IND", "ECB", dict(zip(days, (90.0, 91.0, 92.0))))
                         + rows("TWN", "CBC", {days[0]: 31.0, days[2]: 32.0, pd.Timestamp("2026-12-04"): 33.0}))
    out = monitor.daily_rates(table, ["BRA", "IND", "TWN"])
    assert out.index.tolist() == list(days) and out["TWN"].tolist() == [31, 31, 32]        # closed on the second day, and no fourth day
    late = table[~((table["country"] == "TWN") & (table["obs_date"] > days[0]))].assign(obs_date=lambda t: t["obs_date"].where(t["country"] != "TWN", days[0] - pd.Timedelta(days=9)))
    assert monitor.daily_rates(late, ["BRA", "TWN"])["TWN"].isna().all()                   # too old to stand in


def test_the_ecb_is_not_asked_for_a_currency_it_does_not_have():
    text = ('<x><Cube time="2026-12-01"><Cube currency="USD" rate="1.25"/><Cube currency="BRL" rate="6.25"/><Cube currency="TWD" rate="40"/></Cube></x>')
    out = ecb.parse(text, countries())
    assert out[["country", "value"]].values.tolist() == [["BRA", 5.0]]


def series(values: dict[str, float], source="DEMO") -> pd.DataFrame:
    return pd.DataFrame({"value": list(values.values()), "source": source, "source_url": "https://example.test"}, pd.to_datetime(list(values)))


HELD = [{"as_of": "2025-06-30", "rank": 10, "shares": 50_000_000, "value": 1000.0, "source": "R1", "url": "u1"},
        {"as_of": "2026-06-30", "rank": 7, "shares": 55_000_000, "value": 2200.0, "source": "R2", "url": "u2"}]


def test_spotlight_by_hand():
    month = {f"2025-{m:02}-28": 100.0 for m in range(1, 13)}
    tables = {
        "taiex": series({"2026-11-30": 20000, "2026-12-01": 20500, "2026-12-23": 21000}), "taiex_return": series({"2026-11-30": 100, "2026-12-23": 106}),
        "chip_share": series({"2026-12-23": 55.4}), "tsmc_share": series({"2026-12-23": 44.2}), "tsmc_close": series({"2026-12-23": 1500}),
        "company_weight": series({"2026-08-31": 20.4}),
        "company_local": series({"2025-12-31": 1000}), "company_usd": series({"2025-09-30": 40, "2025-12-31": 45, "2026-09-30": 60}),
        "exports_usd": series({"2025-12-31": 600e9}), "gdp_usd": series({"2025-12-31": 800e9}),
        "exports_month_usd": series(month), "tech_exports_month_usd": series({k: 72.0 for k in month}),
        "geopolitical_risk": series({"2026-11-30": 1.26}), "reserves_usd": series({"2025-11-30": 590e9, "2026-11-30": 610e9}),
        "reserves_months": series({"2025-12-31": 14.0}), "taiex_average": series({"2015-12-31": 8000, "2016-01-31": 7900.4, "2016-02-29": 8400})}
    out = spotlight.build("TWN", tables, HELD)
    items = {i["id"]: i for i in out["items"]}
    assert list(items) == ["index", "chips", "company", "calpers", "exports", "geopolitics", "reserves"]
    # 21,000 against an average of 8,400 in the last month of the chart: two and a half times as much.
    assert items["index"]["value"] == "21,000"
    assert items["index"]["text"].startswith("Up 5.0% since November 30, 2026, and 150.0% above its average for February 2016, where the chart below ends.")
    assert items["index"]["text"].endswith("With dividends the market is up 6.0% over the same days.")
    assert items["chips"]["value"] == "55%" and "TSMC alone is 44%" in items["chips"]["text"] and "holds only 20% in TSMC" in items["chips"]["text"]
    assert items["company"]["value"] == "NT$1,500" and "Up 50.0% this year" in items["company"]["text"]
    assert "In US dollars it was up 50.0% over the 12 months to September 30, 2026." in items["company"]["text"]
    # 1,000 / 50 = $20 a share, then 2,200 / 55 = $40. The number of shares rose by a tenth.
    assert (items["calpers"]["value"], items["calpers"]["date"], items["calpers"]["source"]) == ("$2.20", "2026-06-30", "R2")
    assert "number 7" in items["calpers"]["text"] and "went up 10.0% and the price of one share up 100.0%" in items["calpers"]["text"]
    assert items["exports"]["value"] == "75%" and "were 72% of goods exports" in items["exports"]["text"]
    assert items["geopolitics"]["value"] == "1.3" and items["reserves"]["value"] == "$610" and "it was $590 billion" in items["reserves"]["text"]
    assert out["chart"]["points"] == [{"date": "2016-01-31", "value": 7900}, {"date": "2016-02-29", "value": 8400}]
    assert out["chart"]["note"].startswith("Average of each month to February 2016.")


def test_spotlight_leaves_out_what_is_missing():
    assert spotlight.build("BRA", {}, HELD) is None and spotlight.build("TWN", {}, []) is None
    out = spotlight.build("TWN", {"taiex": series({"2026-12-01": 100, "2026-12-02": 98})}, [])
    # Without a close from the month before, the count starts with the first day that is stored.
    assert [i["id"] for i in out["items"]] == ["index"] and "Down 2.0% since December 1, 2026." in out["items"][0]["text"] and out["chart"] is None
    first = spotlight.build("TWN", {}, HELD[:1])["items"][0]
    assert first["value"] == "$1.00" and "Since then" not in first["text"]


def test_taiwan_is_on_the_list_of_places_once():
    assert places()["TW"].iso3 == "TWN" and sum(p.iso3 == "TWN" for p in places().values()) == 1
    assert not np.isnan(float(next(c for c in countries() if c.iso3 == "TWN").iso_n3))
