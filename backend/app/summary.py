"""The main point of each page in one or two plain sentences. Pure functions: fixed wording around numbers, no AI."""
from __future__ import annotations

from datetime import date

from .facts import number, signed

COUNTS = ("none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
ORDINALS = ("", "", "second ", "third ", "fourth ", "fifth ", "sixth ", "seventh ", "eighth ", "ninth ")
FLAT = 1      # points: a smaller change over a year is called little changed
WATCHED = ("High", "Elevated")


def count(n: int) -> str:
    return COUNTS[n] if n < len(COUNTS) else str(n)


def names(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def place(rank: int, of: int) -> str:
    """Counted from the nearer end: second highest, second lowest."""
    end, n = ("highest", rank) if rank <= (of + 1) // 2 else ("lowest", of + 1 - rank)
    return f"{ORDINALS[n]}{end}" if n < len(ORDINALS) else f"number {rank}"


def lower(name: str) -> str:
    """For use inside a sentence: Inflation becomes inflation, GDP growth stays."""
    return name if name[1:2].isupper() else name[0].lower() + name[1:]


def moved(change: float | None) -> str:
    if change is None:
        return ""
    if abs(change) < FLAT:
        return ", little changed in a year"
    return f", {'up' if change > 0 else 'down'} {number(abs(change))} points in a year"


def leading(moves: list[dict], change: float | None) -> dict | None:
    """The indicator that did most to move the score in the direction it went. `moves` come largest first."""
    return next((m for m in moves if change and (m["delta"] > 0) == (change > 0)), None)


def pressure(categories: list[dict]) -> dict | None:
    """The risk factor with the highest score."""
    scored = [c for c in categories if c["score"] is not None]
    return max(scored, key=lambda c: c["score"]) if scored else None


def overview(rows: list[dict], average: float | None, change: float | None) -> dict:
    """`rows` are the markets, highest risk first. `average` and its 12-month `change` cover the scored ones."""
    scored = [r for r in rows if r["score"] is not None]
    if not scored:
        return {"title": "No market has enough data for a score yet",
                "text": "The data status at the end of this page shows which sources have answered."}
    text = []
    watched = [(band, [r["name"] for r in scored if r["band"] == band]) for band in WATCHED]
    watched = [(band, group) for band, group in watched if group]
    if watched:
        rest = len(scored) - sum(len(group) for _, group in watched)
        text.append("; ".join(f"{names(group)} {'is' if len(group) == 1 else 'are'} in the {band} band"
                              for band, group in watched)
                    + (f"; the other {count(rest)} score{'s' if rest == 1 else ''} lower" if rest else ""))
    else:
        text.append("No market is in the Elevated or High band")
    text.append(f"The average is {number(average)} out of 100{moved(change)}")
    moves = [(r["change_30d"], r["name"]) for r in scored if r["change_30d"] is not None]
    if moves:
        rise, name = max(moves, key=lambda m: m[0])
        text.append(f"{name} rose most in the last 30 days, by {number(rise)} points" if rise > 0
                    else "No score rose in the last 30 days")
    return {"title": f"{scored[0]['name']} has the highest risk score{moved(scored[0]['change_12m'])}",
            "text": ". ".join(text) + "."}


def country(s: dict, top: dict | None, driver: dict | None, ranked: int, provider: str) -> str:
    """Explain today's level separately from its 30-day change on the daily overview."""
    if s["score"] is None:
        return f"{s['name']} has too little data for an overall score. The indicators that do have data are below."
    out = [f"{s['name']} scores {number(s['score'])} out of 100 ({s['band']})"
           + (f", the {place(int(s['rank']), ranked)} of the {count(ranked)} emerging markets"
              if s["rank"] is not None and ranked > 1 else "") + "."]
    if top:
        out.append(f"The largest contribution is {number(top['contribution'])} points from {lower(top['covers'])}.")
    d = s["change_30d"]
    if d is None:
        out.append("There is no comparable score from 30 days ago.")
    elif d == 0:
        out.append("The score is unchanged over 30 days.")
    else:
        out.append(f"The score {'rose' if d > 0 else 'fell'} {number(abs(d))} points in 30 days.")
        if driver:
            subject = driver["short"]
            if driver.get("indicator") == "fx_drawdown":
                subject = ("The currency falling further below its one-year high" if d > 0
                           else "A smaller gap between the currency and its one-year high")
            out.append(f"{subject} {'added' if d > 0 else 'removed'} {number(abs(driver['delta']))} points.")
    if not s["included"]:
        out.append(f"{provider} classes it as {s['class_name'].lower()}, so it is left out of the emerging market averages "
                   "and ranks.")
    return " ".join(out)


SUBJECT = {"own": "This mix scores", "calpers": "These holdings score", "benchmark": "This portfolio scores"}


def portfolio(score: float | None, equal: float | None, markets: int, countries: list[dict], scored_share: float, mode: str = "own") -> str:
    """`equal` is the score of an equal split across the `markets` emerging markets that have a score. `mode` says what is held: see mixes.py."""
    if score is None:
        return "None of these markets has a score yet."
    if equal is None:
        out = [f"{SUBJECT[mode]} {number(score)} out of 100."]
    else:
        d, split = score - equal, f"an equal split across the {count(markets)} emerging markets ({number(equal)})"
        out = [f"{SUBJECT[mode]} {number(score)} out of 100, " + (
            f"about the same as {split}." if abs(d) < 0.5 else
            f"{number(abs(d))} points {'above' if d > 0 else 'below'} {split}.")]
    top = max((c for c in countries if c["risk_share"] is not None), key=lambda c: c["risk_share"], default=None)
    if top and len(countries) > 1:
        out.append(f"{top['name']} adds the most risk: {top['risk_share']:.0%} of the score from "
                   f"{top['score_money']:.0%} of the {'' if scored_share == 1 else 'scored '}holdings.")
    if scored_share < 1:
        out.append(f"{1 - scored_share:.0%} of the holdings have no score and are left out.")
    return " ".join(out)


def disclosed(value: float, share: float, day: str, countries: list[dict]) -> str:
    """CalPERS' shares in two sentences. `value` is in US$ million, and `countries` come largest first."""
    top = countries[:3]
    return (f"On {long_date(day)} CalPERS held ${dollars(value)} of emerging market shares, {number(share)}% of its public equity. "
            f"{names([c['label'] for c in top])} made up {number(sum(c['share'] for c in top), 0)}% of them.")


def sources_of_risk(countries: list[dict], company: dict, sectors: list[dict], volatility: dict | None, tests: list[dict], whole: str,
                    currency: dict, day: str) -> list[dict]:
    """What could hurt these holdings most, each as one figure and one sentence. `currency` is for `day`, in US$ million."""
    first, *next_two = countries[:3]
    industry, chips = sectors[0], next((s for s in sectors if s["name"] == "Semiconductors"), None)
    out = [
        {"label": "Largest market", "value": f"{number(first['share'], 0)}%",
         "text": f"{first['label']}. With {names([c['label'] for c in next_two])} it is {number(sum(c['share'] for c in countries[:3]), 0)}% of these shares."},
        {"label": "Largest company", "value": f"{number(company['share'])}%",
         "text": f"{company['name']}, worth ${dollars(company['value'])}. A 10% fall of its price costs ${dollars(company['value'] / 10)}."},
        {"label": "Largest industry", "value": f"{number(industry['share'], 0)}%",
         "text": f"{industry['name']}, against {number(industry['fund'], 0)}% of the index fund."
                 + (f" Semiconductors are {number(chips['share'], 0)}%." if chips and chips is not industry else "")}]
    if volatility:
        out.append({"label": "Largest source of volatility", "value": f"{volatility['part']:.0%}",
                    "text": f"{volatility['name']}, with {volatility['money']:.0%} of the money. Measured over {volatility['months']} months."})
    known = [t for t in tests if t["impact"] is not None and t["impact"] < 0]
    if known:
        worst = min(known, key=lambda t: t["impact"])
        out.append({"label": "Largest loss in the stress tests", "value": f"${dollars(-worst['usd_m'])}",
                    "text": f"“{worst['name']}”: {number(-worst['impact'], 1)}% of {whole}. A test is not a forecast."})
    sold = -currency["forwards"] / currency["shares"] * 100
    out.append({"label": "Currency risk left open", "value": f"{number(100 - sold, 0)}%",
                "text": f"On {long_date(day)} forward contracts covered {number(sold)}% of the shares in emerging market currencies."})
    return out


def scenarios(results: list[dict], whole: str = "the whole fund") -> str:
    """`results` hold name, impact in percent of the fund, and usd_m if a fund size was given. `whole` names what 100% stands for."""
    known = [r for r in results if r["impact"] is not None]
    if not known:
        return "None of the tests can be estimated for these holdings."
    worst = min(known, key=lambda r: r["impact"])
    if worst["impact"] >= 0:
        return "None of the tests shows a loss for these holdings."
    money = "" if worst["usd_m"] is None else f", or ${dollars(-worst['usd_m'])}"
    return (f"The largest loss is in the test “{worst['name']}”: {number(-worst['impact'], 2)}% of {whole}{money}. "
            "The tests are separate and should not be added up.")


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def equity(rows: list[dict], benchmark: dict, report: dict) -> dict:
    """`rows` are the share markets on the chosen list. Returns are in US dollars, over 12 months."""
    known = [r for r in rows if r["performance"]["year"] is not None]
    if len(known) < 2:
        return {"title": "Too few share markets have data", "text": ""}
    best, worst = (f(known, key=lambda r: r["performance"]["year"]) for f in (max, min))
    broad = benchmark["performance"]["year"]
    text = [f"In US dollars and with dividends, {best['name']} returned {signed(best['performance']['year'])}% and {worst['name']} "
            f"{signed(worst['performance']['year'])}% in the 12 months to {long_date(report['end'])}"
            + ("" if broad is None else f". Emerging markets as a whole returned {signed(broad)}%")]
    window = next((w for w in report["windows"] if w["id"] == "five"), report["windows"][-1])
    swings = [(r["risk"][window["id"]]["volatility"], r["name"]) for r in rows if r["risk"].get(window["id"])]
    if len(swings) > 1:
        period = window["label"] if window["id"] == "all" else f"Over {window['label']}"
        text.append(f"{period}, swings were largest in {max(swings)[1]} ({number(max(swings)[0], 0)}% a year) and "
                    f"smallest in {min(swings)[1]} ({number(min(swings)[0], 0)}%)")
    average = window["correlation"]["average"]
    if average is not None:
        text.append(f"The average correlation between two of these markets was {number(average, 2)}, where 1 means that they always move together")
    return {"title": f"{best['name']}'s shares gained most in the last year, {worst['name']}'s least" if best["performance"]["year"] > 0
            else f"Every share market fell in the last year, {worst['name']}'s most", "text": ". ".join(text) + "."}


def limited(company: str, market: str, fund: float, exchange: float) -> str:
    """Both numbers are the company's part in %: of the fund that stands in for the market, and of the market's stock exchange."""
    return (f"Index names that end in 25/50 limit the weight of single companies, so that US funds may follow them. This matters most in {market}: "
            f"{company} is {number(fund, 0)}% of the fund used here, but {number(exchange, 0)}% of the stock exchange.")


def dollars(millions: float) -> str:
    return f"{number(millions / 1000, 2)} billion" if millions >= 1000 else f"{number(millions, 0 if millions >= 10 else 1)} million"
