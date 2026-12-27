"""Turn a country's results into short, numbered, sourced statements. Pure functions.

The report prints these statements. The AI assistant may use nothing else.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

OWN = "This app's risk model"
GAPS = {"missing": "no data", "stale": "the newest value is too old", "not_connected": "kept out on purpose, see the Equity markets page"}


def number(x: float, digits: int = 1) -> str:
    """Round halves away from zero, as the browser does, so 8.35 reads 8.4 in both places."""
    text = f"{Decimal(str(x)).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP):,}"
    return text.lstrip("-") if float(text.replace(",", "")) == 0 else text


def digits(unit: str) -> int:
    """Same rule as `decimals` in the browser, so text and tables agree."""
    return 2 if unit.startswith("index") else 1


def signed(x: float, digits: int = 1) -> str:
    text = number(x, digits)
    return text if text.startswith("-") or float(text.replace(",", "")) == 0 else f"+{text}"


def change(now: float, before: float | None, exact: float | None = None) -> str:
    """`exact` is the change before rounding, where the page shows one. Rounded scores can differ from it by 0.1."""
    if before is None:
        return "There is no comparable figure 12 months earlier."
    d = round(now - before, 1) if exact is None else exact
    if d == 0:
        return f"Twelve months earlier it was also {number(before)}."
    return f"Twelve months earlier it was {number(before)}, so it {'rose' if d > 0 else 'fell'} by {number(abs(d))} points."


def build(detail: dict, exposure: dict, news: list[dict] = ()) -> list[dict]:
    """`detail` is Service.country(), `exposure` one entry of Service.measured()."""
    s, out = detail["summary"], []

    def add(kind: str, text: str, source: str = OWN, date: str | None = None, url: str | None = None):
        out.append({"id": f"F{len(out) + 1}", "kind": kind, "text": text, "source": source, "date": date, "url": url})

    if s["score"] is None:
        add("score", f"{s['name']} has too little data for an overall score. Coverage is {s['coverage']:.0%}.")
    else:
        rank = f", rank {s['rank']:.0f} (1 is the highest risk)" if s["rank"] else ""
        rank += "" if s["included"] else f", not ranked because its class on the chosen list is {s['class_name']}"
        add("score", f"Overall risk score: {number(s['score'])} out of 100, band {s['band']}{rank}. "
                     + change(s["score"], s["score_year_ago"], s["change_12m"]))
        add("score", f"Uncertainty: {s['coverage']:.0%} of the model's weight has data. Missing data alone would allow "
                     f"a score between {number(s['bounds'][0])} and {number(s['bounds'][1])}."
                     + (" The set of usable indicators changed during the 12 months, which moved part of the score."
                        if s["coverage_changed"] else ""))
    for c in detail["categories"]:
        if c["score"] is not None:
            add("score", f"{c['name']} risk score: {number(c['score'])} out of 100, "
                         f"{c['weight']:.0%} of the overall weight. " + change(c["score"], c["score_year_ago"]))

    moved = {m["indicator"]: m for m in detail["movers"]}
    gaps = []
    for c in detail["categories"]:
        for i in c["indicators"]:
            if i["score"] is None:
                gaps.append(f"{i['name']} ({GAPS.get(i['status'], i['status'])})")
                continue
            d = digits(i["unit"])
            text = (f"{i['name']}: {number(i['value'], d)} ({i['unit']}). "
                    f"Indicator risk score {number(i['score'], 0)} out of 100. {i['direction']}.")
            m = moved.get(i["id"])
            if m and m["value_year_ago"] is not None:
                text += (f" Twelve months earlier the value was {number(m['value_year_ago'], d)} ({m['obs_date_year_ago']}). "
                         f"This {'added' if m['delta'] > 0 else 'removed'} {number(abs(m['delta']))} points "
                         f"{'to' if m['delta'] > 0 else 'from'} the overall score.")
            add("indicator", text, f"{i['source']}: {i['source_series']}", i["obs_date"], i["source_url"])
    if gaps:
        add("gap", "Not in the score: " + "; ".join(gaps) + ".")
    if detail["fx_note"]:
        add("gap", f"Currency note: {detail['fx_note']}")
    if detail["data_note"]:
        add("gap", f"Data note: {detail['data_note']}")
    if detail["score_note"]:
        add("gap", f"Outside the score: {detail['score_note']}")

    beta, fall, fuel = (exposure[k] for k in ("dollar_beta", "worst_fall", "fuel_trade"))
    if beta:
        mid, half = beta["beta"] * 10, 19.6 * beta["se"]
        add("exposure", f"Over the last {beta['n']} months, a 10% rise in the broad US dollar index went with a "
                        f"{number(mid)}% change in the dollar value of the {detail['currency']} "
                        f"(95% range {number(mid - half)}% to {number(mid + half)}%). This is a past relationship, "
                        "not a forecast.", "BIS: WS_XRU and WS_EER (calculated)")
    if fall:
        add("exposure", f"The largest fall of the {detail['currency']} against the US dollar over any 63 trading days "
                        f"since 2008 was {number(abs(fall['value']))}%.", "BIS: WS_XRU (calculated)",
            fall["date"].date().isoformat())
    if fuel:
        add("exposure", f"Net fuel exports: {number(fuel['value'])}% of GDP (negative means a net importer).",
            f"{fuel['source']}: goods trade series (calculated)", fuel["date"].date().isoformat())
    if held := detail["shares"]:
        year, five, proxy = held["performance"]["year"], held["risk"].get("five"), held["proxy"]
        source = f"SEC Form N-PORT: {proxy['name']}, used as a proxy for the market (calculated)"
        if year is not None:
            add("shares", f"Share market, not part of the score: a return of {signed(year)}% in US dollars over the 12 months to {held['end']}, "
                          f"with dividends and after the fund's costs. The broad emerging market fund {held['benchmark']['ticker']} returned "
                          f"{signed(held['benchmark']['performance']['year'])}%.", source, held["end"], proxy["url"])
        if five:
            add("shares", f"Share market, not part of the score: over five years the volatility was {number(five['volatility'])}% a year and the "
                          f"largest fall from a peak {number(abs(five['drawdown']))}%. Its beta to {held['benchmark']['ticker']} was "
                          f"{number(five['beta'], 2)}.", source, held["end"], proxy["url"])
    for n in news:
        add("news", f"Headline: \"{n['title']}\"", n["publisher"], n["date"], n["url"])
    return out
