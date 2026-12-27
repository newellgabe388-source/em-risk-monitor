# Limitations

Figures in this document are from December 24, 2026.

## The score

- **Weights and curves are judgement.** They have not been fitted to defaults, crises or returns. The Methodology page shows how much the weights matter, but not how much the curves do.
- **It has not been validated.** Nobody has tested whether high scores precede bad outcomes. Do not say the score predicts anything.
- **Averages hide extremes.** China's sovereign category is near 100, yet its overall score is below 30, because its other categories are low.
- **Inflation counts three times**, in the inflation, real rate and inflation momentum indicators.

## What the indicators miss

- **Managed currencies look calm.** Saudi Arabia's peg gives almost zero volatility. Turkey's measured volatility was about 1% in December 2026 while the lira had lost about 17% in a year. The risk is a sudden break, which volatility cannot see.
- **High real interest rates score as safe.** Brazil's real rate of about 9% scores zero on the monetary indicator, though it also drives the interest bill that scores 100 under sovereign risk.
- **Governance data is slow.** It is an annual, survey-based measure of perceptions. The monthly geopolitical index reacts faster but measures something else: press attention.
- **The geopolitical index sees the world from English-language newsrooms.** It counts articles in ten US, UK and Canadian papers. It misses tension they do not cover, and it can rise because a country is mentioned in a story about another one.
- **It is noisy for countries that get little coverage.** Malaysia's reading rests on about seven articles a month.
- **It scores change, not level.** Long-running tension becomes the new normal and stops scoring.
- **A few unusual days can dominate volatility.** Brazil's 90-day figure was 24.4% in December 2026. Without its three largest days it would have been 13.5%. When such days leave the window, the score falls although nothing has improved.

## Taiwan

- **A low score is not low risk.** Taiwan scores 8.1, the lowest of all. The score measures the economy, public finances, currency and institutions. It does not measure how likely a conflict in the Taiwan Strait is, or what one would cost.
- **It does not see concentration either.** The chip industry is more than half of the listed market value, and TSMC alone is 44%. The page for Taiwan shows both, outside the score.
- **Definitions differ a little.** Reserves leave out gold, unemployment comes from the IMF, and the central bank's discount rate stands for the policy rate. No comparable figure for interest payments was found, so coverage is 84%.
- **The daily share index starts when you do.** The stock exchange offers the current month only. The app keeps the days it has seen.

## The data

- **Share prices are not in the score**, so the most a country can reach is 90% coverage. They are measured on their own page. [Risk methodology](RISK_METHODOLOGY.md#step-3-weight-and-combine) gives the reasons.
- **External debt is missing** for Malaysia, Poland and Saudi Arabia, and usable interest data is missing for China, India, Indonesia and Taiwan. Scores compare countries on slightly different sets of indicators.
- **Latest does not mean current.** Annual figures describe 2025 at best, and the IMF's latest completed years can still be estimates.
- **History uses revised data.** It is not what an investor would have seen at the time.
- **Verification checks copying and arithmetic, not truth.** `make verify` shows that the app matches its sources and follows its own method. It cannot show that a source is right or that the method is good.
- **Unemployment is modelled** and may not match national figures.

## Which markets count as emerging

- **CalPERS' own list is not public.** It uses a customised FTSE index. This project uses FTSE Russell's published classes, so a market that CalPERS left out or added would not show here.
- **Lists change.** FTSE Russell and MSCI each announce changes once a year. The file must then be updated by hand. It shows the day of the last check.
- **Averages over the last 12 months use today's list**, not the list of each month.

## Share markets

- **A fund is not the market.** Costs are already taken off, 0.5% to 0.75% a year for one country, and so are taxes on dividends.
- **Many funds must limit their largest companies.** TSMC is 20% of the Taiwan fund and 44% of the stock exchange, so the fund understates what one company can do. Over five years this changed the volatility of Taiwan by about one point, and that of CalPERS' shares by 0.2 points.
- **The figures arrive late.** On December 24, 2026 the newest month that all funds had reported was August. Taiwan's share index then stood 20% below its average for October, and none of the monthly figures show that fall yet. The page for Taiwan does.
- **Five years is short.** Sixty months leave out 2008 and early 2020. Value at risk rests on the three or four worst of them.
- **Betas and correlations are averages.** In a crisis markets tend to fall together, and losses can be larger than these figures suggest.
- **The two views differ.** The daily one uses Nasdaq's indexes, which choose companies in another way and have no costs. It has no index for Saudi Arabia.

## CalPERS' disclosed shares

- **The list is 18 months old.** It shows June 30, 2025. CalPERS has traded since, and nobody outside knows what it holds today.
- **Three dates cannot be joined.** Securities, portfolio sizes and currencies are published for different days. The app never combines them.
- **The countries are this project's work, not CalPERS'.** 94% of the value was matched by a rule, 5% was decided by hand, and 1% ($812 million) has no country. Many Chinese companies are registered in the Cayman Islands. They are counted as China here, as in the indexes.
- **Futures and swaps are not counted.** CalPERS uses them, so its real exposure to a market can be higher or lower than its shares suggest.
- **What it holds inside a country is not measured.** One fund stands in for all shares of a market. The tracking error on the page covers country choices alone, and CalPERS' own figure for the whole of public equity is on another basis.
- **The four emerging market portfolios remain closed.** Only their size and return are public. The index fund mode is an estimate of what such money could hold.
- **The index fund is not CalPERS' benchmark.** It follows another FTSE index, and its report is one month younger than the list.
- **Industry groups are this project's own.** 3% of the value has no industry.

## Portfolio and scenarios

- **Daily currency coverage is narrower than score coverage.** The ECB covers nine of the currencies here and Taiwan's central bank one, at another time of day. The Saudi riyal is absent. An omitted weight has unknown impact. The model does not infer a zero move from a peg.
- **The currency effect assumes constant local asset prices and no hedges.** It omits local returns, trading, fees, cash flows and liability changes. Country of exposure can differ from currency of denomination.
- **A watch flag prompts research.** The cutoffs are illustrative, and even a comparable 30-day score change can include revisions or publication lags. The monitor does not measure a fund's liabilities, liquidity needs or funding ratio.
- **The weighted score ignores diversification.** It is an average, not portfolio risk. The volatility beside it does count how markets move together, but only among the emerging markets, not with the rest of a fund.
- **The app does not know what your own mix holds.** Each scenario assumes one asset type for everything, so scenario results cannot be compared like for like or added up. For the disclosed shares and the index fund, tests for bonds are skipped.
- **Two of the nine scenarios rest on assumed sensitivities**, rising rates and sovereign credit, and the fuel scenario does in part. They use round numbers chosen by judgement. The tilt is also judgement.
- **Measured does not mean stable.** Slopes describe the last 60 months. Turkey's on the dollar is −0.34 with a range that includes zero, because its currency was managed. It would be wrong to read that as protection from a strong dollar. Brazil's beta is 0.65, and its range runs from 0.2 to 1.1.
- **No month in the data contains a conflict in the Taiwan Strait.** The Taiwan test shows how markets moved with Taiwan's shares in ordinary times.
- **A peg scores zero until it breaks.** Saudi Arabia shows almost no loss in both currency scenarios.
- **The dollar index contains these currencies.** China and Mexico have large weights in it, so part of their measured sensitivity is built in.
- **The sovereign scenario hits China hardest**, because its public debt and deficit are high. It ignores that China owes little of its debt abroad.
- **Turkey's fuel imports look low** in the World Bank data (about 7% of goods imports), so its loss from higher fuel prices is probably understated. The cause has not been checked.
- **Worst currency falls mostly date from 2008.** They are not a limit on what could happen.

## Global conditions

- **They are context, not part of the score.** A rise in US yields affects every country at once, so it says little about which one is riskier.
- **The largest past rise is not a limit.** It only covers the years since 2006.

## Headlines and AI briefings

- **Headlines are a sample.** Only English headlines from about 50 listed publishers are kept, and only if they contain the right words. An empty list does not mean nothing happened.
- **Keywords make mistakes.** A headline can name a country and still be about something else. The risk factor beside it is the one it mentions most, not a judgement of the story.
- **Coverage is uneven.** On December 24, 2026 the app held 215 headlines for India and 14 for South Africa. That reflects which publishers are listed and what GDELT reads, not how much is happening.
- **After a long break, headlines are missing.** The app reads back 24 hours. GDELT's search could fill older gaps, but it refuses most requests.
- **Headlines arrive about an hour late**, and the time shown can be when GDELT first saw the article rather than when it was published.
- **AI briefings have not been run against the live service.** They were tested with a stand-in that returns prepared replies, because a real call needs a paid account. Read your first few closely.
- **The AI check compares numbers, not meaning.** See [RISK_METHODOLOGY.md](RISK_METHODOLOGY.md#ai-briefings).

## The software

- Designed for a single server process with small audiences. The [restricted public demo](docs/PUBLIC_DEMO.md) still has no login or independent security review. Never enter actual positions or private fund information.
- Accessibility was checked with an automated scan and a few keyboard steps, not by people who use screen readers. Automated scans miss many problems.
- The sources can change without notice. The World Bank had already renamed its governance series when this was built, and its ordinary page for them is empty.
