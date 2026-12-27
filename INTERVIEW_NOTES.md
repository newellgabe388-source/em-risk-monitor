# Interview notes

For an interview with a public equity team. The figures are from December 24, 2026. **The evening before, run `make refresh` and `make verify`, and update what has changed.**

## Thirty-second version

> I wanted to see how country risk reaches a real portfolio. So I built a monitor for eleven emerging markets on public data. It scores each market from 0 to 100, measures the risk of its shares separately, and applies both to the emerging market shares that CalPERS has published. Every number can be traced to its source, and the tool shows how sure it is. It is my own educational project and uses public documents only.

Say openly that you built it with an AI coding assistant. What you need to own is the reasoning: why these measures, what they cannot show, and what you would change. Also read the 52 decisions under `by_hand` in [`calpers/mapping.yaml`](calpers/mapping.yaml), because you may be asked about one.

## Before you start

- Open every page once, so that nothing loads for the first time in front of others.
- On **Equity markets**, choose **Monthly fund returns**. The daily indexes belong to Nasdaq and are for your own use only.
- Save the Portfolio page and Taiwan's report as PDF, as a reserve. The app also works without a connection, on the last data it downloaded. Only the daily indexes and the US rates need one.

## Demo (about five minutes)

1. **Overview.** Brazil ranks first at 49.7, up 12.5 points in a year, 7.7 of them from a more volatile currency. Under "Where the risk comes from", switch to **Uncertainty**. Brazil and South Africa both have a possible rank of 1 to 2, so the tool does not claim to separate them.
2. **Taiwan.** It has the lowest score, 8.1. Read out the box: a low score is not low risk. Then show what the score cannot see. Chip companies are 57% of the share market, and TSMC alone is 44%. CalPERS held $4.19 billion of TSMC on June 30, 2026.
3. **Portfolio.** These are CalPERS' disclosed shares of June 30, 2025: $20.3 billion in emerging markets, 9% of its public equity. China, Taiwan and India make up 75%. Under "Where the risk comes from", switch from **Risk score** to **Volatility**. Taiwan goes from 8% to 27%, China from 39% to 55%.
4. **Stress test these shares.** If the emerging market fund fell by 25%, these shares would lose about $5.0 billion, or 2.2% of all public equity. The range is 1.6% to 2.9%. Move the slider.
5. **Equity markets.** Taiwan returned 93% in the year to August 2026, the emerging market fund 21%. Then say what this page does not show yet: on December 24, Taiwan's index stood 20% below its October average.
6. **Methodology.** Show one formula and why it matters. Finish with `make verify`: a second program downloads the data again and repeats the maths.

## What CalPERS says in public

From the [program review of Global Public Equity](https://www.calpers.ca.gov/documents/202609-invest-agenda-item06e-01-a/download?inline) and the [Trust Level Review](https://www.calpers.ca.gov/documents/202609-invest-agenda-item06b-01-a/download?inline) of September 2026. The figures are for June 30, 2026.

| What it says | Where | What it means here |
|---|---|---|
| $242 billion, 51% of it managed actively. One-year return 24.15%, 1.68 points above the benchmark | Program review, page 3 | The list of securities is a year older. Since then, $34 billion moved to active strategies (page 7), so it will look different today |
| Forecast volatility 19.3%, forecast tracking error 0.39 points | Page 3 | Those come from a risk model. Mine are measured from past returns, for the emerging part only |
| A theme: "Focus on active management in less efficient markets" | Page 5 | A reason to look at emerging markets one by one |
| A concern: "AI thematics: market concentration, capex, and productivity" | Page 5 | Taiwan: one industry, one company |
| "Risk measures are calculated using monthly returns" | Page 28 | The same choice as here |
| Taiwan is 1.3% of the whole pension fund and 2.5% of its reference portfolio | Trust Level Review, page 30 | This is the whole fund with its private assets, so do not compare it with the shares on the Portfolio page |
| Since July 1, 2026 the whole fund is measured against one reference portfolio: 75% shares, 25% US Treasuries | Page 53 | Country risk has to be seen across asset classes |

## Questions to expect

### CalPERS' shares

**Are these CalPERS' real holdings?**
Yes, but old ones. It is the list of securities of June 30, 2025, and CalPERS trades every day. For its four emerging market portfolios it publishes only a size and a return, so I show no countries for them. The index fund mode is an estimate and says so.

**The list has no countries. Where do they come from?**
Index funds must report the country and the price of everything they hold. Value divided by shares gives a price, so each line was compared by price and name with the reports of 18 funds. That settled 94% of the value. Another 5% was decided by hand, each with a written reason, and 1% is still open and shown as such. As a check, twelve currencies were compared with CalPERS' own totals: ten agree within 1%, the real and the rand within 2%.

**Why is Taiwan 8% of the score but 27% of the volatility?**
The score looks at the country: low debt, large reserves, sound institutions. Volatility looks at the share market: one industry and one company. Neither is wrong, so I show both and do not merge them.

**What does "27% of the volatility" mean?**
A market's part is its weight times its covariance with the whole mix, divided by the variance of the mix. The parts add up to 100%. India shows why this matters. It is 20% of the money but 8% of the volatility, because its shares swing less and move less with the others.

**What surprised you in the list?**
Banks and other finance are 30% of these shares, against 21% in the index fund. China Construction Bank has twice its index weight. India is 2.5 points below the index fund. The list does not say why, so I would rather ask than guess.

**Is your tracking error of 0.7% comparable with theirs?**
No. Mine counts only the different country weights against an index fund, inside the emerging part. The choice of companies comes on top. Theirs is a forecast for all public equity.

**What does a value at risk of $1.2 billion mean?**
Over the last 60 months, this mix would have lost more than 6.3% in about one month out of twenty. It does not say how bad those months were: the three worst averaged 8.1%. The figure rests on a few months, so I call it rough.

### Share markets

**Why funds and not the MSCI or FTSE indexes?**
The index returns are licensed. US funds report their monthly return to the SEC, and anyone may use that. The price is that costs are taken off, the figures arrive one to four months late, and some funds limit single companies.

**How much does that limit matter?**
TSMC is 20% of the Taiwan fund and 44% of the exchange. Against an index without the limit, Taiwan's volatility is 1 point higher and its five-year return almost 4 points a year higher. The volatility of the CalPERS mix changes by only 0.2 points.

**Why monthly returns?**
Taipei closes before São Paulo opens, so daily returns do not cover the same news. Over a month that hardly matters.

**What does Taiwan's beta of 1.37 tell you?**
When the emerging market fund moved by 1%, Taiwan moved by 1.37% on average. The standard error is 0.14, so a fair range is 1.1 to 1.6. Part of it is built in, because Taiwan is a large part of that fund.

**Why is share risk not part of the country score?**
The free data arrives too late for a score that should be current, and it would move every score before I have studied the effect. So it stays apart, and the page says so.

### Classification

**Why is Poland not in the ranking?**
CalPERS uses a customised FTSE index, and FTSE Russell has counted Poland as developed since September 2018. MSCI still calls it emerging. One switch changes the whole dashboard, and the scores stay the same because they do not depend on the peer group.

**Does the choice of list matter in practice?**
Yes, because of South Korea, which is developed for FTSE and emerging for MSCI. In the year to August 2026 the MSCI fund returned 36% and the FTSE fund 21%. Korean shares more than doubled in that time. Without them, I estimate about 20% for the MSCI fund as well.

### The country score

**Why these weights?**
They are illustrative. I could not defend 20% over 18%, so I tested it: every weight is varied by up to 50%, a thousand times. Taiwan stays tenth and Saudi Arabia ninth in at least nine runs out of ten, while China moves between fifth and eighth. I can stand behind the first statement and not the second.

**Why not z-scores?**
A z-score is relative to the peer group, so a country can look safer because others got worse. Fixed curves keep the meaning constant over time. The cost is that I chose the curve points. As a check, ranking by peer percentile gives almost the same order, with a rank correlation of 0.99.

**What do you do about missing data?**
I do not fill it in. The rest is re-weighted, and each score shows its coverage and the best and worst case. Re-weighting quietly assumes that the missing item looks like the average of the others, and I would say so.

**Does the score predict anything?**
I have not shown that, so I do not claim it. A fair test needs data as it was known at the time, and my history uses revised data.

**Why did Brazil's score jump by 12.5 points in a year?**
Mostly because of its currency. Volatility over 90 days is 24%, against 10% a year ago. Three days made much of that, above all October 26, 2026. Without them it would be 13.5%. When they leave the window in early 2027, the score will fall even if nothing has improved.

**Why does Turkey rank only fifth, with inflation at 30%?**
Its government debt is low, its real policy rate is positive, and its managed currency shows little volatility. The last one is a weakness of the measure: the lira still fell 17% from its one-year high. This is the result I would challenge first.

**Taiwan faces the threat of a conflict. Why does the score not show it?**
The geopolitical index compares each country with its own ten-year average. Taiwan stands at 1.2 times normal, so a constant threat hardly shows. I did not invent a number for the chance of a war. I put a warning beside the score instead.

### Stress tests

**Where do the sensitivities come from?**
Most are measured: how each market moved with the emerging market fund, with Taiwan or with the dollar over 60 months, or a repeat of a real event such as early 2020. The fuel test mixes measured trade balances with an assumed effect. The two tests for bonds are assumed, and they are skipped for share portfolios.

**Which result do you trust least?**
The fall of Taiwan's market. It shows a loss of $2.6 billion if that market drops by 30%. The links to other markets come from the last five years, and no month in them contains a conflict in the Taiwan Strait. One could close markets and stop chip supplies everywhere.

**You changed one test. Why?**
The equity selloff used to assume that markets with a high stress score fall most. That gave Taiwan the smallest loss, although only China has a higher beta. Measured betas replaced the assumption. The reason is written in the methodology.

**Why can't you add the results up?**
The events overlap: a strong dollar already is a currency fall. And each test treats the holdings in its own way.

### Data and checks

**How do you know the numbers are right?**
They are calculated twice. A second program downloads the data again, for Taiwan by other routes, and repeats the maths with separate code. On December 24, 2026 it checked 188 indicator values, 30 currency moves and 124 share market values without a difference. That proves the copying and the arithmetic, not the sources or my method. So I also compared sources with each other. TSMC's price from a fund report, for example, equals CalPERS' value divided by its number of shares.

**What happens when a source fails?**
The last good values stay, the source is marked as failed, and values that get too old stop being scored. I tested this by cutting off every source at once.

**Why is some data not stored?**
FRED does not allow it, and the daily share indexes belong to Nasdaq. So the app fetches them live, keeps nothing and leaves them out of the scores. Reading the licence is part of the job.

**Where do the headlines come from?**
From GDELT, a free index of world news. The app keeps those from about 50 listed publishers that name a country and a risk topic. Keywords make mistakes, so headlines never change a score.

**What did the AI assistant do?**
Answer in your own words: what it wrote, what you decided, and what you checked yourself.

**What would you do next?**
Test whether the score says anything about the future, with data as it was known at the time. Then look inside each country, because one fund per market hides which companies are really held.

**What would change with institutional data?**
Today's positions would replace the list of June 2025, licensed index returns would replace the funds, and a risk model would replace five years of monthly returns. The structure would stay.

## Questions to ask them

1. How do you decide which emerging markets are inefficient enough for active management?
2. The list for June 2025 has more banks than the index. Does that come from the factor-weighted part, or from the managers?
3. How does country risk reach your decisions, now that the whole fund is measured against one reference portfolio?

## Concepts to explain unaided

- Total return against price return
- Volatility, and why monthly figures are multiplied by √12
- Beta and its standard error
- Tracking error and the information ratio. The program review shows a target of 0.50 for active equities (page 12)
- Value at risk against conditional value at risk
- A holding's part of the volatility, and why it differs from its part of the money
- Correlation, and why it tends to rise in a crisis
- Current account deficit, and what a "sudden stop" is
- Why foreign-currency debt gets heavier when the currency falls
- Greenspan–Guidotti rule: reserves should cover debt due within a year
- Real interest rate, and why investors care about it
- Funded status, and why a pension fund cares about large losses as well as average returns

## Handle with care

- Give the date with every holding: "as disclosed for June 30, 2025". Never call the index fund mode CalPERS' portfolio.
- Do not present this as a copy of any CalPERS tool, or repeat details of internal projects or staff that you heard about in private conversation.
- Say "measured risk", not "risk". Say "illustrative", not "calibrated". Say "would have lost", not "will lose".
- Do not suggest what CalPERS should buy or sell. The tool cannot know that.
- Someone may ask why the page shows the currency table of 2026 and not the one for the date of the list. In the 2025 table several labels do not seem to fit their figures. Say that this is your reading of it, and that you may be missing something.
