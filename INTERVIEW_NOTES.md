# Interview notes

Figures are from the 22 December 2026 refresh. **Refresh and re-check them before any interview.**

## Thirty-second version

> I wanted to understand how country risk feeds into a diversified portfolio, so I built a monitor for ten emerging markets using World Bank, IMF, BIS and geopolitical news data. It scores each country from 0 to 100 across six categories. What I care about most is that every number can be traced to its source, and that the tool shows how uncertain its own rankings are.

If you used an AI coding assistant, say so when asked. What you need to own is the reasoning: why these indicators, what the score cannot do, and what you would change.

## Demo (about four minutes)

1. **Overview.** Brazil ranks first at 49.8 and South Africa second at 43.6. Point at the rank ranges: both are 1–2, so the tool does not claim to separate them.
2. **Brazil.** Up 12.8 points in a year, 7.8 of them from currency volatility. Open the indicator table and follow one number to its source. Then open the research report.
3. **Compare Brazil, Mexico and Turkey.** Turkey's lira looks calmer than Mexico's peso on volatility, yet has fallen further. That shows why one metric is not enough.
4. **Portfolio and Scenarios.** Enter a few weights. Compare each country's share of weight with its share of the weighted score. Then open the dollar scenario and show which results are measured and which are assumed.
5. **Methodology.** Move a weight, apply it, and see whether the ranking changes.

## Questions to expect

**Why these weights?**
They are illustrative. I could not defend 20% over 18%, so I tested it: each weight is varied by up to 50% a thousand times. Saudi Arabia stays tenth throughout the 5th to 95th percentile range, while China moves between fifth and ninth. So I can stand behind the first statement and not the second.

**Why not z-scores?**
A z-score is relative to the peer group, so a country can look safer because others got worse. Fixed curves keep the meaning constant over time. The cost is that I chose the curve points. As a check, ranking by peer percentile gives nearly the same order, with a rank correlation of 0.99.

**What do you do about missing data?**
I do not fill it in. I re-weight what is left, show coverage, and show the best and worst case. Re-weighting quietly assumes the missing item looks like the average of the rest, and I would say so.

**How do you know the numbers are right?**
I calculate them twice. A second program downloads the values again and repeats the maths without using the main code. On 22 December 2026 all 171 values and ten scores matched. That proves the copying and the arithmetic. It does not prove the sources or my method, which is why I also compared the IMF, World Bank, BIS and Federal Reserve data with each other.

**What happens when a data source goes down?**
The last good values stay, the source is marked as failed, and values that get too old stop being scored. I tested this by cutting off every source at once.

**Does it predict anything?**
I have not tested that, so I do not claim it. A fair test needs data as it was known at the time. My history uses revised data.

**Why does Turkey rank only fourth, with inflation near 30%?**
Its government debt is low, its real policy rate is now positive, and its managed currency shows little volatility. The last one is a weakness of the measure. This is the result I would challenge first.

**Why would a pension fund care about country risk?**
The same country can appear in public equity, private equity, infrastructure and debt at once. Looking at each separately can hide a concentration. A total-fund view asks what the combined exposure is, and what else falls when that country does.

**How is this different from portfolio risk?**
The score describes countries. Portfolio risk also needs position sizes, volatilities and correlations. A weighted average of country scores ignores diversification completely.

**How did you build the scenarios?**
Two are measured. For the dollar, I regress each currency's monthly change on the broad dollar index over 60 months: a 10% dollar rise goes with about a 17% fall in the zloty and 14% in the rand. For currencies, I replay each one's worst three months since 2008. The fuel scenario combines measured trade balances with an assumed effect. Rates, sovereign credit and equities use assumed sensitivities, which the tool labels and lets you change.

**Which scenario result do you trust least?**
Turkey in the dollar scenario. It shows a 3% loss, but the range runs from a 12% loss to a 5% gain. The currency was managed over that period, so history understates the risk.

**Why can't you add the scenarios together?**
Each treats the holdings as a different asset, and the events overlap. A strong dollar is already a currency depreciation.

**What does an effective number of countries tell you?**
It is one over the sum of squared shares. Five countries held at 30, 25, 20, 15 and 10% are only as spread out as 4.4 equal positions. It counts positions, not correlation, so it still overstates diversification.

**What would you do next?**
Point-in-time data, so I can test whether the score means anything. Then equity data, once I find a source whose terms allow it.

**How do you measure geopolitical risk?**
With the Caldara–Iacoviello index, which counts newspaper articles about geopolitical tension. I compare each country with its own ten-year average, because the raw level mostly reflects how much coverage a country gets. In November 2026 Saudi Arabia ran at 2.3 times its normal level. It measures press attention, not events.

**Why did scores fall when you added it?**
Eight of ten did. Before, the gap was filled by re-weighting, which quietly assumed the missing value matched the governance scores. Actual news tension was near normal for most countries. It taught me that "leaving out" missing data is still an assumption.

**Why are US yields and oil not in the score?**
They hit every country at once, so they do not help rank them. What differs is how exposed each country is, and that is what the external and fuel measures capture. I show global conditions beside the scores and use past moves to judge whether my scenario shocks are realistic.

**Why is FRED handled differently from your other data?**
Its terms do not allow storing or caching the data. So I fetch it live, keep nothing, and leave it out of the scores and the AI. Checking what a data licence allows is part of the job.

**How do you stop the AI making things up?**
It only sees numbered facts from my own calculations, and must cite them. Then code checks every number against the cited facts and deletes sentences that fail. That catches invented figures. It does not catch bad reasoning or a wrong direction, so a person still has to read it.

## Concepts to be able to explain unaided

- Current account deficit, and what a "sudden stop" is
- Why foreign-currency debt gets heavier when the currency falls
- Greenspan–Guidotti rule: reserves should cover debt due within a year
- Real interest rate, and why investors care about it
- Volatility against drawdown
- Regression slope (beta) and its standard error
- Duration: why bond prices fall when yields rise
- Funded status, and why a pension fund cares about large losses as well as average returns

## Handle with care

- Do not present this as a copy of any CalPERS tool, or repeat details of internal projects or staff you heard about in private conversation.
- Say "measured risk", not "risk". Say "illustrative", not "calibrated".
