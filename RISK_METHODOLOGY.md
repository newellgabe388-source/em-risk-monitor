# Risk methodology

This dashboard measures two things and keeps them apart:

1. **[Country risk](#country-risk).** A score from 0 to 100 for each market, from public data on its economy, finances, currency and politics.
2. **[Share market risk](#share-market-risk).** What share prices did: returns, volatility, falls, and how markets move together. It never changes a score.

Both feed the [portfolio](#portfolio-analytics) and [scenario](#scenarios) pages. The [AI briefing](#ai-briefings) is optional and changes nothing.

# Country risk

The score answers one question: **how does this country look today on a fixed set of publicly measurable risk indicators?** It runs from 0 to 100, and higher means more measured risk. It is not a default probability, a return forecast or a credit rating.

All weights and curves are illustrative judgements in [`config/risk_model.yaml`](config/risk_model.yaml).

## Which markets count as emerging

Index providers disagree, so the choice is written down in one file, [`config/classifications.yaml`](config/classifications.yaml), with the document each class comes from, its date and the day it was last checked.

- **FTSE Russell is the default,** because CalPERS names its public equity benchmark "Custom FTSE All World, All Cap Equity". MSCI's list can be chosen instead, and then applies to every page.
- **The choice matters.** In the 12 months to August 31, 2026 the MSCI fund returned 35.5% and the FTSE fund 21.0%. South Korea, which only MSCI counts as emerging, explains almost all of the gap. A Korean fund (FLKR) returned 155%, and the country made up 11% to 23% of the MSCI fund. Without it, that fund would have returned about 20%, estimated from its quarterly filings.
- **Averages, ranks, flags and summary sentences cover only the markets on the chosen list.** Poland has been developed for FTSE since September 2018 and emerging for MSCI. So under FTSE it keeps its page, history and score, but has no rank and is not in the average.
- **The list never changes a score.** Scores use fixed curves, so no market is scored against its peers.

## Step 1: Pick the observation

For each indicator, take the latest observation dated on or before the scoring date. Two checks apply:

- **Projections are never scored.** IMF data includes forecasts. Any annual value for the current year or later is stored, flagged and left out of scoring.
- **Old data counts as missing.** Each indicator has a `max_age_days`.

## Step 2: Normalise to 0-100

Each indicator has a curve of fixed points. Values between points are interpolated, and values outside them are held at the end score.

Example: government debt uses `[20 → 0, 100 → 100]`. Debt of 70% of GDP scores (70 − 20) / (100 − 20) × 100 = **62.5**.

The curve also sets direction. Debt slopes up, growth slopes down, and inflation is V-shaped because deflation is also a problem.

**Why fixed points rather than z-scores or percentiles?**

| Method | Strength | Weakness |
|---|---|---|
| **Fixed points (used)** | A score means the same thing across years, and adding a country changes no one else's score | The points are judgement |
| Z-score across peers | No judgement about thresholds | A country looks safer just because others got worse; one extreme inflation reading distorts everyone |
| Percentile rank | Robust to outliers | Hides how large the gaps are |

Because the points are judgement, the app also ranks countries by percentile and reports how far the two orderings agree (Methodology page).

## Step 3: Weight and combine

Indicators combine into six category scores, and categories into the overall score, by weighted average.

| Category | Weight | Indicators (weight inside category) |
|---|---:|---|
| Macroeconomic | 20% | `gdp_growth` 35%, `inflation` 35%, `unemployment` 30% |
| Sovereign credit | 20% | `gov_debt` 40%, `fiscal_balance` 30%, `interest_burden` 30% |
| Financial market | 20% | `fx_vol` 30%, `fx_drawdown` 20%, `equity_vol`* 30%, `equity_drawdown`* 20% |
| External vulnerability | 15% | `current_account` 30%, `reserves_months` 30%, `external_debt` 20%, `short_term_debt` 20% |
| Political and geopolitical | 15% | `political_stability` 40%, `rule_of_law` 15%, `gov_effectiveness` 15%, `geopolitical_risk` 30% |
| Monetary | 10% | `real_policy_rate` 60%, `inflation_momentum` 40% |

\* In the framework but deliberately not scored. Share prices are now measured on the Equity markets page, and they stay out of the score for two reasons. The effect on every country's score has to be studied before it is accepted. And the figures that may be stored and published arrive one to four months late, while these indicators allow 45 days. Until then they count against coverage for every country.

A weighted average lets strength in one area offset weakness in another. A geometric mean or a "worst category" rule would penalise a single severe weakness more. The average was chosen because it splits exactly into contributions; read the category breakdown for concentrated weaknesses.

## Step 4: Handle missing data

Nothing is filled in or estimated.

1. Missing indicators drop out, and the rest of the category is re-weighted to 100%.
2. A category needs at least **50%** of its weight in data, or it is not scored.
3. A country needs at least **60%** of total weight in data, or it shows "insufficient data".

Re-weighting has a hidden assumption: the missing indicator looks like the average of the others. So each score is shown with:

- **Coverage:** the share of model weight backed by data.
- **Missing-data bounds:** the score if every missing indicator were 0, and if every one were 100. The width in points equals 100 minus coverage.

## Step 5: Show uncertainty from the weights

The weights are assumptions, so the app varies them. Each weight is multiplied by a random factor from 0.5 to 1.5, rescaled, and all countries are re-scored 1,000 times with a fixed random seed. The app reports the 5th to 95th percentile of each country's score and rank.

If two countries' rank ranges overlap heavily, **do not claim one is riskier than the other.**

These ranges cover weight choice only. They do not cover curve choice, data revisions or measurement error.

## Step 6: Explain changes

Each indicator's contribution is its effective weight × its normalised score. Contributions add up exactly to the overall score, so the change in score is exactly the sum of the changes in contribution. That is how "What moved the score" is built.

If data arrives or expires between the two dates, effective weights shift too. The app flags this, because part of the move is then due to coverage rather than risk.

## Calculated indicators

| Indicator | Formula |
|---|---|
| `fx_vol` | Standard deviation of the last 90 daily log changes in USD value × √252 |
| `fx_drawdown` | Latest USD value ÷ highest value in the last 252 trading days − 1 |
| `real_policy_rate` | Month-end policy rate − latest 12-month inflation for that month |
| `inflation_momentum` | 12-month inflation − the same figure 12 months earlier |
| `geopolitical_risk` | Average GPR index over the last 3 months ÷ its average over the 10 years before that |

### Taiwan

The World Bank, the BIS and the ECB cover Taiwan only in part. Its own central bank and statistics bureau publish the missing figures under an open licence, so three ratios are worked out here on the World Bank's definitions:

| Indicator | Formula | At the end of 2025 |
|---|---|---:|
| `reserves_months` | Foreign exchange reserves ÷ (year's imports of goods, services and primary income ÷ 12) | 602.6 ÷ (520.6 ÷ 12) = 13.9 months |
| `external_debt` | External debt ÷ (GDP + net primary income) | 244.0 ÷ 947.7 = 25.7% |
| `short_term_debt` | External debt with an original maturity of up to one year ÷ reserves | 222.2 ÷ 602.6 = 36.9% |

Amounts are in US$ billion. Two differences remain: the World Bank counts gold in the reserves and Taiwan's figure does not, and unemployment comes from the IMF instead of the International Labour Organization's model. Interest payments have no comparable source, so that gap stays open.

**A low score is not low risk.** Taiwan has the lowest score of all markets covered. The score has no measure of how likely a conflict in the Taiwan Strait is, or of how much the share market depends on one company. The page says so beside the score.

## Scoring geopolitical news

The Geopolitical Risk (GPR) index is the share of articles in ten US, UK and Canadian newspapers that discuss geopolitical tension and mention the country.

**The raw level is not comparable across countries.** Over the last ten years China averaged about 180 such articles a month and Malaysia about 7, largely because China gets more coverage. Scoring the level would mostly score fame. So each country is compared with its own past: 1 means "as usual" and scores 0, and 3 times the usual scores 100. Since 2008, across the eleven countries, the median ratio is 0.98, one month in ten is above 2.1 and one in a hundred is above 4.6.

**What zero means.** No unusual tension in the news. It does not mean no geopolitical risk: a country with permanent tension also scores zero until things get worse. The annual political stability indicator is there to capture the level.

**Effect of adding it.** Before this indicator was connected, its weight was spread over the governance indicators, as if it matched their average. The measured values were mostly near normal, so on December 22, 2026 eight of the ten scores of that time fell, by 0.6 to 2.5 points. Saudi Arabia rose by 1.9 and Poland by 0.4. No rank changed. This shows how much re-weighting can assume without saying so.

## Historical scores

History is monthly. Currency, inflation and policy-rate indicators move monthly; annual indicators step once a year.

**History uses today's revised data, not what was known at the time.** Annual data for 2015 enters at December 2015, though it was published in 2016 and revised later. The history is useful for describing the past. It must not be used to claim the score would have predicted anything.

## Monitoring changes

The Overview shows the largest one-day share and currency moves by absolute size on the selected list. It keeps the sign of each return. Returns are in US dollars and each column shows its own last observation date. The comparison uses displayed precision, one decimal for shares and two for currencies. Ties go to the first three-letter country code in alphabetical order. A missing market cannot win, and if every return is missing or rounds to zero there is no mover. These highlights do not affect country scores.

The overview recalculates the score for exactly 30 calendar days before the scoring day, with the same weights and the same vintage of the source series. The change is today's unrounded score minus that earlier score. If either score is unavailable or the indicators receiving positive effective weight differ, the 30-day comparison is withheld. Country pages attribute comparable changes to individual contributions. The separate 12-month view retains its coverage warning.

The average score gives each market on the chosen list with a score today equal weight. Its small chart shows up to 13 observations: today and the month ends before it, on a vertical range of its own. If a country has no score on an earlier date, the line has a gap there.

"Markets to look at first" uses three illustrative rules in [monitor.py](backend/app/monitor.py). A country appears once if any rule applies, with all its reasons. A market whose `score_note` says the score cannot see a known risk is included as well. If fewer than three remain, the next highest scores fill the row and are labelled as such.

- The model assigns the Elevated or High band.
- Its comparable score rises by at least 3 points over 30 calendar days.
- Its currency loses at least 2% of its USD value over five ECB publication intervals.

The latter two rules use unrounded changes. Missing data cannot trigger a change rule. These are research prompts with no estimated probabilities. They do not change model weights, scores or limits.

## Daily currency monitor

The ECB quotes local units and USD per euro. Divide the local quote by the USD quote for the same date to get local units per USD, called *q*. A currency's percentage return in USD is 100 × (*q* at start ÷ *q* at end − 1). A move from 5 to 6.25 local units per dollar gives −20%.

The 1, 5 and 20 days count intervals between published reference rates. They can span weekends or holidays. Each currency needs both endpoints on the common calendar. There is no interpolation. The moves disappear when the latest reference date is over five calendar days old. The model's FX volatility, drawdown and stress inputs continue to use the longer BIS series.

The ECB has no New Taiwan dollar. Its rate against the US dollar is the closing rate between banks from Taiwan's central bank, matched to the ECB's dates. If Taiwan's market was closed on one of them, the last close counts, up to five days back. The two sources fix their rates at different hours. The Saudi riyal is in neither source.

## Known overlaps

Inflation affects three indicators: `inflation`, `real_policy_rate` and `inflation_momentum`. A country with an inflation problem is therefore penalised more than once, by design but worth stating. The three governance indicators are also highly correlated, so they carry reduced weights.

---

# Share market risk

This part describes what shares did. It is separate from the score, for the reasons under [Step 3](#step-3-weight-and-combine).

## What stands for each market

| View | Data | May be stored and published? |
|---|---|---|
| **Monthly** (always available) | The total return of one US fund for each market, as reported to the US Securities and Exchange Commission on Form N-PORT | Yes, the filings are public |
| **Daily** (with your own FRED key) | Nasdaq's total return index for each market | No. Personal use only, fetched live and never stored |

Every figure is in US dollars with dividends reinvested, unless a label says otherwise. A fund is a stand-in, not the market:

- Its costs are already taken off: 0.5% to 0.75% a year for one country.
- It becomes public one to four months after the month it describes.
- Index names that end in 25/50 limit single companies, so that US funds may follow them. This matters most in Taiwan, where TSMC is 20% of the fund and 44% of the stock exchange. Against an index without that limit, Taiwan's volatility is about one point higher and its return over five years almost four points a year higher, part of which is the fund's costs and taxes. The volatility of the CalPERS mix changes by 0.2 points.

The benchmark is Vanguard's FTSE emerging markets fund (VWO), or iShares' broad MSCI fund (IEMG) if you choose MSCI's list. CalPERS' own FTSE index is customised and not published.

## The measures

*r* is the return in one month, as a fraction. The daily view uses daily returns and 252 instead of 12.

| Measure | Formula | Why it matters to an institutional investor |
|---|---|---|
| Return | (1 + *r*₁) × (1 + *r*₂) × … − 1. Beyond one year it is given per year: total growth ^ (1 ÷ years) − 1 | What was earned, dividends included. Every other measure is built on it |
| Return against the benchmark | Return of the market − return of the benchmark | A fund is judged against its benchmark. A gain that trails it still counts as a shortfall |
| Return in local money | Value in dollars × local currency per dollar, then the return of that | What the companies did, without the exchange rate |
| Currency effect | Return in dollars − return in local money | What the exchange rate added or took. Emerging currencies are seldom hedged, so an investor carries it in full |
| Volatility | Standard deviation of *r* × √12 | The usual unit of risk. Funds set asset mixes, forecasts and limits in it |
| Largest fall (maximum drawdown) | Lowest value of: level ÷ highest level so far − 1 | How deep a loss was and how long it lasted. A fund that pays pensions cannot always wait for the recovery |
| Sharpe ratio | Average of (*r* − cash) ÷ its standard deviation × √12. Cash is the three-month US Treasury yield at the start of the month ÷ 12 | Reward for each unit of risk, so a calm and a wild market can be compared |
| Beta | Covariance of market and benchmark ÷ variance of the benchmark | Separates the risk that comes with the benchmark from the risk added by choosing a market |
| Value at risk, 95% | The 5th percentile of past returns, with the sign reversed (historical method, no assumed distribution) | States a bad month as a number that a board can discuss |
| Conditional value at risk | Average loss in the months at or below that percentile | Says how bad the bad months were, which value at risk leaves out |
| Correlation | Covariance of two markets ÷ the product of their standard deviations. Rolling: over the last 24 months, or 52 weeks | Spreading money protects only if markets do not fall together. Correlations tend to rise in a crisis, when protection is needed most |

### A worked example

Five monthly returns of a market: +4%, −2%, +1%, −5%, +3%. The benchmark in the same months: +2%, −1%, +1%, −3%, +2%. Cash earned 0.3% a month.

- **Return:** 1.04 × 0.98 × 1.01 × 0.95 × 1.03 − 1 = **+0.73%**.
- **Volatility:** the returns average 0.2%. The squared distances from it add up to 54.8. Divide by 4 (one less than the number of returns) and take the root: 3.70% a month, × √12 = **12.8%** a year.
- **Largest fall:** the level peaks at 1.040 after the first month and bottoms at 0.978 after the fourth: 0.978 ÷ 1.040 − 1 = **−6.0%**.
- **Beta:** the products of the two distances from average add up to 31.8, and the benchmark's squared distances to 18.8. 31.8 ÷ 18.8 = **1.69**.
- **Correlation:** 31.8 ÷ √(54.8 × 18.8) = **0.99**.
- **Sharpe ratio:** the average return above cash is 0.2 − 0.3 = −0.1% a month. −0.1 ÷ 3.70 × √12 = **−0.09**.

Value at risk needs more months than this. With 60 of them sorted from the worst, the 5th percentile lies between the third and the fourth worst, close to the fourth. Conditional value at risk is then the average of the three worst.

## Choices behind the numbers

- **Monthly returns.** Markets close at different hours, so daily returns in Taipei and São Paulo do not cover the same news. Monthly ones largely avoid that. CalPERS' own public review of its equity programme (September 2026, page 28) also works out volatility, Sharpe ratio and tracking error from five years of monthly returns.
- **Weekly returns for beta and correlation in the daily view,** for the same reason.
- **At least 60 returns for value at risk.** With fewer, 5% is less than three months. Even at 60 it rests on three or four, so the page calls it rough.
- **No gaps are bridged.** If a fund misses a month, its history starts after the gap.
- **The same months for everyone.** All figures end in the newest month that every fund has reported.

## How this was checked

- Fund returns against the funds' own annual reports (ten funds, to August 31, 2025): within 0.2 points over one year, and within 0.03 points a year over five.
- Fund returns against Nasdaq's indexes, month by month: correlations of 0.95 to 0.995.
- TSMC's price, worked out from a fund's holding, against CalPERS' own value ÷ shares on June 30, 2025 and 2026: equal to the cent.
- `make verify` recomputes every measure with separate code after reading the newest filings again.

---

# AI briefings

Optional, and never part of the score. The steps are:

1. Python turns the country's results into numbered facts, each with a source and date.
2. The model receives those facts and nothing else. It must name the facts behind every sentence.
3. Software removes a sentence if it cites no fact, cites one that does not exist, contains a number that is not in its cited facts (rounding is allowed), describes an event without citing a headline, or uses words such as "buy" or "overweight".
4. The page shows what is left, with sources, and says how many sentences were removed.

**What the check cannot do.** It compares numbers, not meaning. "Rose by 3 points" passes when the fact says "fell by 3 points", and so does a number written as a word. It cannot judge whether the reasoning is sound. Read the briefing as a draft.

---

# Portfolio analytics

## Three portfolios, never mixed

| Portfolio | Where the weights come from | Label on every page |
|---|---|---|
| **CalPERS' shares** | The list of securities that CalPERS published for June 30, 2025. 100% is all public equity of its main pension fund, $225.7 billion | Actual holdings, published by CalPERS |
| **Index fund** | Country weights of Vanguard's FTSE emerging markets fund, applied to $13.92 billion, the disclosed size of CalPERS' four emerging market portfolios on December 31, 2025 | Estimate, not CalPERS' holdings |
| **Your own mix** | Weights that you type in | Hypothetical |

The code that works out the results is the same for all three. CalPERS publishes the size and return of its four emerging market portfolios, but not their countries, so the dashboard never shows countries for them.

CalPERS discloses three things on three dates: every security (June 30, 2025), the size of each portfolio (December 31, 2025), and shares by currency (June 30, 2026). They are shown separately and never combined.

## From a list of names to countries

The list gives a name, a number of shares and a value, and no country. Index funds must report the country, currency and price of everything they hold. So `make calpers` compares each line with the filings of 18 funds:

1. **Read the list** from the PDF by the position of its columns. The sum must equal the total that CalPERS prints.
2. **Match by price and name.** Value ÷ shares is a price. Two companies rarely share both the price on one day and a similar name.
3. **Match the rest by name alone,** and then every word has to agree.
4. **Decide what is left by hand,** with a written reason in [`calpers/mapping.yaml`](calpers/mapping.yaml), or leave it without a country.

| Matched by | Share of the value |
|---|---:|
| Same price and name | 92.4% |
| By hand | 4.8% |
| Name alone | 1.8% |
| Without a country | 1.0% ($812 million) |

As a check, `make calpers` compares the result with CalPERS' own totals by currency for the same day, leaving out receipts that trade in US dollars. Of the twelve currencies that belong to one country, ten agree within 1%, the Brazilian real and the South African rand within 2%. Several labels in that table do not fit their figures, so each row was identified by the exchange rate it implies.

Industries come from the funds' shareholder reports. The groups are this project's own, not an official classification.

## Measures from the country score

| Measure | Formula | Why it matters |
|---|---|---|
| Share | Country weight ÷ total weight | How the holdings are split |
| Concentration (HHI) | Sum of squared shares. 1 = one country; 0.1 = ten equal ones | However many names are on the list, a few may decide the result |
| Effective number | 1 ÷ HHI | "As concentrated as this many equal holdings". Used for companies too |
| Risk score of a portfolio | Sum of share × country score | The average country risk of what is held |
| Part of the score | Share × country score ÷ the portfolio's score | Which market the score comes from |

**What this score is not.** It is not volatility or an expected loss. Averaging ignores correlation, so it gives no credit for diversification: two countries scoring 40 average 40 whether they move together or in opposite directions.

A holding without a score is left out, the other shares are scaled up, and the page says how much was scored. Shares of the money and shares of the risk are compared over the same markets.

## Measures from share returns

*w* is a market's share of the holdings that have a fund with a full history, and *C* the covariance matrix of the last 60 monthly returns × 12.

| Measure | Formula | Why it matters |
|---|---|---|
| Volatility | √(Σ over every pair of markets of *w*ᵢ × *w*ⱼ × *C*ᵢⱼ) | Counts how markets move together, which the score cannot do |
| If all moved together | Σ *w*ᵢ × volatility of market *i* | The gap to the line above is what spreading the money achieved |
| Part of the volatility | *w*ᵢ × (*C w*)ᵢ ÷ variance of the mix. The parts add up to 100% | Which holding uses up the risk budget. Often not the largest one |
| Tracking error from country weights | Volatility of Σ (*w*ᵢ − the index fund's share) × return | The risk of ending up away from the benchmark, from country choices alone. Large funds set a limit for the whole of it |
| Value at risk in dollars | Value at risk of the mix × value of the holdings covered | Turns a percentage into an amount |

**Worked example.** 60% in a market with 30% volatility, 40% in one with 20%, correlation 0.5. Variance: 0.6² × 0.3² + 0.4² × 0.2² + 2 × 0.6 × 0.4 × 0.5 × 0.3 × 0.2 = 0.0532. Volatility: **23.1%**, against 26% if both moved together. The first market's part: 0.6 × (0.6 × 0.09 + 0.4 × 0.03) ÷ 0.0532 = **74.4%**, although it holds 60% of the money.

**Why both views are shown.** On December 24, 2026, Taiwan was 23% of the scored part of CalPERS' disclosed shares. It made up 8% of the risk score and 27% of the volatility. The country score sees a well-run economy with large reserves. The share market sees one industry and one company.

**Limits.** Today's weights are applied to all past months. One fund stands in for all shares of a market, so what CalPERS holds inside a country is not measured. Weights are of the emerging market shares only: how they move with the rest of public equity is not measured either.

## Whole-fund effects

The recent currency view treats the weights as starting exposures, fully unhedged, with local asset prices held constant. It multiplies each weight in percent of the whole by that currency's five-fixing return in percent, divides by 100, and sums only available contributions. Missing weights are excluded without rescaling. Coverage equals the weight with a usable return divided by the total weight.

CalPERS' report for June 30, 2026 supports the assumption: forward contracts covered 0.8% of its shares in emerging currencies.

For the currency view and each individual scenario, multiply the whole-fund percentage effect by 100 for basis points, or by 10 times the fund size in USD billions for USD millions. Both conversions precede rounding. For example, 2% of a fund losing 10% and 1% gaining 5% imply −0.15% of the whole fund, or −15 basis points. For a hypothetical $200 billion fund that is −$300 million. Another unmeasured 1% allocation would reduce coverage to 75% without changing the measured subtotal.

# Scenarios

Each scenario gives a hypothetical percentage change in value for each country. The portfolio impact is the sum of weight × change. Results are **illustrative sensitivities, not forecasts**, and no probability is attached. All settings are in [`config/scenarios.yaml`](config/scenarios.yaml).

| Scenario | Change in value for market *i* | Where the sensitivity comes from |
|---|---|---|
| US dollar appreciation | β*i* × rise in the dollar | **Measured.** Slope of the currency's monthly log changes in US dollar value on those of the BIS broad dollar index, both from monthly averages, last 60 months |
| Currency depreciation | Worst fall*i* × chosen share | **Measured.** The currency's largest fall in US dollar value over 63 trading days, counting windows that end in 2008 or later |
| Fuel price shock | Net fuel exports*i* (% of GDP) × price change × effect | **Mixed.** Trade balance is measured; its effect on asset values is assumed |
| Rising global rates | −rise × loss per point × tilt*i* | **Assumed**, tilted by the external vulnerability score |
| Sovereign deterioration | −widening × loss per point × tilt*i* | **Assumed**, tilted by the sovereign credit score |
| Equity selloff | −fall × β*i* | **Measured.** Slope of the market's monthly returns on the emerging market fund's, last 60 months |
| Fall of Taiwan's share market | −fall × slope*i* on Taiwan. For Taiwan itself the slope is 1 | **Measured.** Slope of the market's monthly returns on Taiwan's, last 60 months |
| Repeat of early 2020 | Return*i* from December 31, 2019 to March 31, 2020 × chosen share | **Measured.** The start of the pandemic |
| Repeat of 2021 to 2022 | Return*i* from February 28, 2021 to October 31, 2022 × chosen share | **Measured.** The time in which Chinese shares lost more than half of their value |

**Tests for shares and for bonds.** CalPERS' disclosed shares and the index fund are known to be shares. The two tests that treat holdings as government bonds are skipped for them, and the page names what it skipped.

**What changed in December 2026, and why.** The equity selloff used to assume that markets with a high market-stress score fall most. That gave Taiwan the smallest loss of all, although its shares moved by 1.37% for each 1% of the emerging market fund in the last five years, more than any other market except China. A measured beta replaced the assumption. The Taiwan test and the two repeats are new. The repeats do not depend on any slope, so they show what happens when the average relationship does not hold. No country score is affected.

**The Taiwan test cannot describe a war.** No month in these data contains a conflict in the Taiwan Strait. One could close markets, freeze holdings and stop chip supplies, and cost far more than past relationships suggest.

**Tilt.** Tilt*i* = 1 + tilt × (category score − 50) ÷ 50. With the default tilt of 0.5, a country scoring 0 takes half the average loss, one scoring 50 the average, and one scoring 100 one and a half times.

**Ranges.** For a measured slope, the range is the slope ± 1.96 standard errors. Where a sensitivity is assumed, the range is that sensitivity ± 50%. The portfolio range moves every country's sensitivity the same way at once. That is exact for an assumed sensitivity, which is one number shared by all, and deliberately wide for the estimated slopes, whose errors would partly cancel. The currency scenario and the two repeats use observed events, so they have no range.

**Why the results must not be added up.** Each scenario treats the holdings as a different kind of asset (bonds, equities, or local currency), and the events overlap. A strong dollar *is* a currency depreciation.

**Simplifications.** Effects are linear, with no bond convexity. Except in the Taiwan test there are no knock-on effects between countries, and there is no policy response and no recovery. A country without the data a scenario needs is shown as "not estimated", never as zero. No holding loses more than 100%.
