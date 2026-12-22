# Risk methodology

The score answers one question: **how does this country look today on a fixed set of publicly measurable risk indicators?** It runs from 0 to 100, and higher means more measured risk. It is not a default probability, a return forecast or a credit rating.

All weights and curves are illustrative judgements in [`config/risk_model.yaml`](config/risk_model.yaml).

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

\* In the framework but not connected to a source yet. These count against coverage for every country.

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

Each indicator's contribution is its effective weight × its normalised score. Contributions add up exactly to the overall score, so the change in score is exactly the sum of the changes in contribution. That is how the "drivers of change" chart is built.

If data arrives or expires between the two dates, effective weights shift too. The app flags this, because part of the move is then due to coverage rather than risk.

## Calculated indicators

| Indicator | Formula |
|---|---|
| `fx_vol` | Standard deviation of the last 90 daily log changes in USD value × √252 |
| `fx_drawdown` | Latest USD value ÷ highest value in the last 252 trading days − 1 |
| `real_policy_rate` | Month-end policy rate − latest 12-month inflation for that month |
| `inflation_momentum` | 12-month inflation − the same figure 12 months earlier |
| `geopolitical_risk` | Average GPR index over the last 3 months ÷ its average over the 10 years before that |

## Scoring geopolitical news

The Geopolitical Risk (GPR) index is the share of articles in ten US, UK and Canadian newspapers that discuss geopolitical tension and mention the country.

**The raw level is not comparable across countries.** Over the last ten years China averaged about 180 such articles a month and Malaysia about 7, largely because China gets more coverage. Scoring the level would mostly score fame. So each country is compared with its own past: 1 means "as usual" and scores 0, and 3 times the usual scores 100. Since 2008, across the ten countries, the median ratio is 0.97, one month in ten is above 1.95 and one in a hundred is above 3.8.

**What zero means.** No unusual tension in the news. It does not mean no geopolitical risk: a country with permanent tension also scores zero until things get worse. The annual political stability indicator is there to capture the level.

**Effect of adding it.** Before this indicator was connected, its weight was spread over the governance indicators, as if it matched their average. The measured values were mostly near normal, so on 22 December 2026 eight of ten scores fell, by 0.6 to 2.5 points. Saudi Arabia rose by 1.9 and Poland by 0.4. No rank changed. This shows how much re-weighting can assume without saying so.

## Historical scores

History is monthly. Currency, inflation and policy-rate indicators move monthly; annual indicators step once a year.

**History uses today's revised data, not what was known at the time.** Annual data for 2015 enters at December 2015, though it was published in 2016 and revised later. The history is useful for describing the past. It must not be used to claim the score would have predicted anything.

## Known overlaps

Inflation affects three indicators: `inflation`, `real_policy_rate` and `inflation_momentum`. A country with an inflation problem is therefore penalised more than once, by design but worth stating. The three governance indicators are also highly correlated, so they carry reduced weights.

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

You enter hypothetical weights by country, as a percentage of a whole portfolio. They may add up to less than 100%. The rest is shown as "not analysed" and is assumed to be neither safe nor risky.

| Measure | Formula | Reads as |
|---|---|---|
| Share | Country weight ÷ total entered weight | How the entered part is split |
| Concentration (HHI) | Sum of squared shares | 1 = one country; 0.1 = ten equal ones |
| Effective number of countries | 1 ÷ HHI | "As concentrated as holding this many equal positions" |
| Exposure-weighted score | Sum of share × country score | The average measured risk of what you hold |
| Risk contribution | Share × country score | Adds up to the weighted score |

If a held country has no score, it is left out of the weighted score, the other shares are scaled up, and the page says how much weight was scored.

**What the weighted score is not.** It is not volatility, value at risk or an expected loss. Averaging ignores correlation, so it gives no credit for diversification: two countries scoring 40 average 40 whether they move together or in opposite directions.

# Scenarios

Each scenario gives a hypothetical percentage change in value for each country. The portfolio impact is the sum of weight × change. Results are **illustrative sensitivities, not forecasts**, and no probability is attached.

| Scenario | Change in value for country *i* | Where the sensitivity comes from |
|---|---|---|
| US dollar appreciation | β*i* × rise in the dollar | **Measured.** Slope of monthly currency changes on changes in the BIS broad dollar index, last 60 months |
| Currency depreciation | Worst fall*i* × chosen share | **Measured.** The currency's largest 63-trading-day fall since 2008 |
| Fuel price shock | Net fuel exports*i* (% of GDP) × price change × effect | **Mixed.** Trade balance is measured; its effect on asset values is assumed |
| Rising global rates | −rise × loss per point × tilt*i* | **Assumed**, tilted by the external vulnerability score |
| Sovereign deterioration | −widening × loss per point × tilt*i* | **Assumed**, tilted by the sovereign credit score |
| Equity selloff | −fall × sensitivity × tilt*i* | **Assumed**, tilted by the financial market score |

**Tilt.** Tilt*i* = 1 + tilt × (category score − 50) ÷ 50. With the default tilt of 0.5, a country scoring 0 takes half the average loss, one scoring 50 the average, and one scoring 100 one and a half times.

**Ranges.** For the dollar, the range is the slope ± 1.96 standard errors. Where a sensitivity is assumed, the range is that sensitivity ± 50%. The portfolio range moves every country's sensitivity the same way at once. That is exact for an assumed sensitivity, which is one number shared by all, and deliberately wide for the estimated slopes, whose errors would partly cancel. The currency scenario repeats an observed event, so it has no range.

**Why the results must not be added up.** Each scenario treats the holdings as a different kind of asset (bonds, equities, or local currency), and the events overlap. A strong dollar *is* a currency depreciation.

**Simplifications.** Effects are linear, with no bond convexity. There are no knock-on effects between countries, no policy response and no recovery. A country without the data a scenario needs is shown as "not estimated", never as zero.
