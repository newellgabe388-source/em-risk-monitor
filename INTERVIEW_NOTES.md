# Interview notes

Figures are from the 22 December 2026 refresh. **Refresh and re-check them before any interview.**

## Thirty-second version

> I wanted to understand how country risk feeds into a diversified portfolio, so I built a monitor for ten emerging markets using World Bank, IMF and BIS data. It scores each country from 0 to 100 across six categories. What I care about most is that every number can be traced to its source, and that the tool shows how uncertain its own rankings are.

If you used an AI coding assistant, say so when asked. What you need to own is the reasoning: why these indicators, what the score cannot do, and what you would change.

## Three-minute demo

1. **Overview.** Brazil ranks first at 50.7 and South Africa second at 44.9. Point at the rank ranges: both are 1–2, so the tool does not claim to separate them.
2. **Brazil.** Up 12.7 points in a year, 7.8 of them from currency volatility. Open the indicator table and follow one number to its source.
3. **Compare Brazil, Mexico and Turkey.** Turkey's lira looks calmer than Mexico's peso on volatility, yet has fallen further. That shows why one metric is not enough.
4. **Methodology.** Move a weight, apply it, and see whether the ranking changes.

## Questions to expect

**Why these weights?**
They are illustrative. I could not defend 20% over 18%, so I tested it: each weight is varied by up to 50% a thousand times. Saudi Arabia stays tenth throughout the 5th to 95th percentile range, while China moves between fifth and ninth. So I can stand behind the first statement and not the second.

**Why not z-scores?**
A z-score is relative to the peer group, so a country can look safer because others got worse. Fixed curves keep the meaning constant over time. The cost is that I chose the curve points. As a check, ranking by peer percentile gives nearly the same order, with a rank correlation of 0.98.

**What do you do about missing data?**
I do not fill it in. I re-weight what is left, show coverage, and show the best and worst case. Re-weighting quietly assumes the missing item looks like the average of the rest, and I would say so.

**Does it predict anything?**
I have not tested that, so I do not claim it. A fair test needs data as it was known at the time. My history uses revised data.

**Why does Turkey rank only fourth, with inflation near 30%?**
Its government debt is low, its real policy rate is now positive, and its managed currency shows little volatility. The last one is a weakness of the measure. This is the result I would challenge first.

**Why would a pension fund care about country risk?**
The same country can appear in public equity, private equity, infrastructure and debt at once. Looking at each separately can hide a concentration. A total-fund view asks what the combined exposure is, and what else falls when that country does.

**How is this different from portfolio risk?**
The score describes countries. Portfolio risk also needs position sizes, volatilities and correlations. A weighted average of country scores ignores diversification completely.

**What would you do next?**
Portfolio weights and scenarios, then a monthly geopolitical index, because the governance data is annual. After that, point-in-time data to test whether the score means anything.

## Concepts to be able to explain unaided

- Current account deficit, and what a "sudden stop" is
- Why foreign-currency debt gets heavier when the currency falls
- Greenspan–Guidotti rule: reserves should cover debt due within a year
- Real interest rate, and why investors care about it
- Volatility against drawdown
- Funded status, and why a pension fund cares about large losses as well as average returns

## Handle with care

- Do not present this as a copy of any CalPERS tool, or repeat details of internal projects or staff you heard about in private conversation.
- Say "measured risk", not "risk". Say "illustrative", not "calibrated".
