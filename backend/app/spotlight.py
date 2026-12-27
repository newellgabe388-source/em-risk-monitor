"""Figures that matter for one market only, shown on its page. Pure, and never part of a score.

A market gets a panel by adding a function to MARKETS below. Each figure is left out if its data are missing.
"""
from __future__ import annotations

import pandas as pd

from .facts import number
from .summary import dollars

SINCE = "2016-01-31"    # start of the chart


def words(day: pd.Timestamp, short: bool = False) -> str:
    return f"{day:%B %Y}" if short else f"{day:%B} {day.day}, {day.year}"


def change(now: float, before: float) -> str:
    """Up 3.1% or down 3.1%."""
    d = (now / before - 1) * 100
    return f"{'up' if d >= 0 else 'down'} {number(abs(d))}%"


def taiwan(s: dict[str, pd.DataFrame], held: list[dict]) -> dict:
    """`s` holds one table per series, indexed by date, with the columns value, source and source_url. `held` is what CalPERS published
    about its TSMC shares, oldest first."""
    out = []

    def last(series: str) -> tuple[pd.Timestamp, float] | None:
        return (s[series].index[-1], float(s[series]["value"].iloc[-1])) if series in s else None

    def before(series: str, months: int) -> float | None:
        """The value the same number of months earlier, for monthly and quarterly data."""
        day = s[series].index[-1] - pd.DateOffset(months=months) + pd.offsets.MonthEnd(0)
        return float(s[series]["value"].get(day)) if day in s[series].index else None

    def add(key: str, label: str, series: str, value: str, text: str, unit: str = ""):
        row = s[series].iloc[-1]
        out.append({"id": key, "label": label, "value": value, "unit": unit, "text": text, "date": s[series].index[-1].date().isoformat(),
                    "source": row["source"], "url": row["source_url"]})

    if index := last("taiex"):
        day, level = index

        def month_to_date(series: str) -> tuple[float, pd.Timestamp]:
            v = s[series]["value"]
            earlier = v[v.index < day.replace(day=1)]      # the last close of the month before, once it is stored
            base = earlier.index[-1] if len(earlier) and (day.replace(day=1) - earlier.index[-1]).days <= 10 else v[v.index >= day.replace(day=1)].index[0]
            return float(v[base]), base
        base, start = month_to_date("taiex")
        text = f"{change(level, base).capitalize()} since {words(start)}"
        if (average := last("taiex_average")) and average[0] < day:
            # The chart ends with this month, so without the comparison its last point would pass for today's level.
            text += (f", and {number(abs(level / average[1] - 1) * 100)}% {'above' if level >= average[1] else 'below'} its average for "
                     f"{words(average[0], short=True)}, where the chart below ends")
        text += ". This is the price index, without dividends."
        if "taiex_return" in s and s["taiex_return"].index[-1] == day:
            text += f" With dividends the market is {change(float(s['taiex_return']['value'].iloc[-1]), month_to_date('taiex_return')[0])} over the same days."
        add("index", "TAIEX share index", "taiex", number(level, 0), text)
    if "chip_share" in s and "tsmc_share" in s:
        text = (f"Share of all listed companies, by value. TSMC alone is {number(last('tsmc_share')[1], 0)}%, so Taiwan's market is close to a bet on "
                "one industry and one company.")
        if weight := last("company_weight"):
            text += f" The fund behind the return figures on this page holds only {number(weight[1], 0)}% in TSMC, because its index limits single companies."
        add("chips", "Semiconductors in the share market", "chip_share", f"{number(last('chip_share')[1], 0)}%", text, "of the market")
    if "tsmc_close" in s:
        day, price = last("tsmc_close")
        text, own = "Closing price of one share, without dividends.", s.get("company_local")
        if own is not None and pd.Timestamp(day.year - 1, 12, 31) in own.index:
            text += f" {change(price, float(own['value'][pd.Timestamp(day.year - 1, 12, 31)])).capitalize()} this year in New Taiwan dollars."
        if "company_usd" in s and (year := before("company_usd", 12)):
            when, usd = last("company_usd")
            text += f" In US dollars it was {change(usd, year)} over the 12 months to {words(when)}."
        add("company", "TSMC share price", "tsmc_close", f"NT${number(price, 0)}", text)
    if held:
        before_that, now = (held[-2] if len(held) > 1 else None), held[-1]
        text = f"{now['shares']:,} shares of its main pension fund, number {now['rank']} among its largest stock holdings."
        if before_that:
            more, dearer = now["shares"] / before_that["shares"], (now["value"] / now["shares"]) / (before_that["value"] / before_that["shares"])
            text += (f" On {words(pd.Timestamp(before_that['as_of']))} it was ${dollars(before_that['value'])}. Since then the number of shares "
                     f"went {change(more, 1)} and the price of one share {change(dearer, 1)}.")
        out.append({"id": "calpers", "label": "TSMC shares that CalPERS disclosed", "value": f"${number(now['value'] / 1000, 2)}", "unit": "billion",
                    "text": text, "date": now["as_of"], "source": now["source"], "url": now["url"]})
    if "exports_usd" in s and "gdp_usd" in s:
        both = s["exports_usd"]["value"].to_frame("exports").join(s["gdp_usd"]["value"].rename("gdp"), how="inner")
        if len(both):
            text = f"Goods and services sold abroad in {both.index[-1].year}, compared with the size of the economy."
            if "tech_exports_month_usd" in s and len(s["tech_exports_month_usd"]) >= 12:
                part = s["tech_exports_month_usd"]["value"].iloc[-12:].sum() / s["exports_month_usd"]["value"].iloc[-12:].sum() * 100
                text += (f" Electronic parts, computers and related equipment were {number(part, 0)}% of goods exports in the 12 months to "
                         f"{words(s['tech_exports_month_usd'].index[-1], short=True)}.")
            add("exports", "Dependence on exports", "exports_usd", f"{number(both['exports'].iloc[-1] / both['gdp'].iloc[-1] * 100, 0)}%", text, "of GDP")
    if geopolitics := last("geopolitical_risk"):
        add("geopolitics", "Geopolitical tension in the news", "geopolitical_risk", number(geopolitics[1]), "Normal is its own average over ten years. "
            "This index counts newspaper articles. It does not measure how likely a conflict is.", "times normal")
    if "reserves_usd" in s:
        day, amount = last("reserves_usd")
        text = "Held by the central bank, without gold."
        if year := before("reserves_usd", 12):
            text += f" A year earlier it was ${number(year / 1e9, 0)} billion."
        if cover := last("reserves_months"):
            text += f" At the end of {cover[0].year} it covered {number(cover[1])} months of imports."
        add("reserves", "Foreign exchange reserves", "reserves_usd", f"${number(amount / 1e9, 0)}", text, "billion")

    chart = None
    if "taiex_average" in s:
        t = s["taiex_average"].loc[SINCE:]
        chart = {"title": "TAIEX since 2016", "source": t["source"].iloc[-1],
                 "note": f"Average of each month to {words(t.index[-1], short=True)}. Price index, without dividends.",
                 "url": t["source_url"].iloc[-1], "points": [{"date": d.date().isoformat(), "value": round(float(v))} for d, v in t["value"].items()]}
    return {"items": out, "chart": chart, "note": "Background for this market. Only two of these figures are also in the risk score: reserves, as months of "
                                                  "imports, and the geopolitical index."}


MARKETS = {"TWN": taiwan}


def build(iso3: str, series: dict[str, pd.DataFrame], held: list[dict]) -> dict | None:
    made = MARKETS[iso3](series, held) if iso3 in MARKETS else None
    return made if made and made["items"] else None
