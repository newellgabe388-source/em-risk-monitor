# Limitations

## The score

- **Weights and curves are judgement.** They have not been fitted to defaults, crises or returns. The Methodology page shows how much the weights matter, but not how much the curves do.
- **It has not been validated.** Nobody has tested whether high scores precede bad outcomes. Do not say the score predicts anything.
- **Averages hide extremes.** China's sovereign category is near 100, yet its overall score is below 30, because its other categories are low.
- **Inflation counts three times**, in the inflation, real rate and inflation momentum indicators.

## What the indicators miss

- **Managed currencies look calm.** Saudi Arabia's peg gives almost zero volatility. Turkey's measured volatility was about 1% in December 2026 while the lira had lost about 16% in a year. The risk is a sudden break, which volatility cannot see.
- **High real interest rates score as safe.** Brazil's real rate of about 9% scores zero on the monetary indicator, though it also drives the interest bill that scores 100 under sovereign risk.
- **Governance data is slow.** It is an annual, survey-based measure of perceptions. The monthly geopolitical index reacts faster but measures something else: press attention.
- **The geopolitical index sees the world from English-language newsrooms.** It counts articles in ten US, UK and Canadian papers. It misses tension they do not cover, and it can rise because a country is mentioned in a story about another one.
- **It is noisy for countries that get little coverage.** Malaysia's reading rests on about seven articles a month.
- **It scores change, not level.** Long-running tension becomes the new normal and stops scoring.
- **One unusual day can dominate volatility.** About half of Brazil's 90-day figure in December 2026 came from three days.

## The data

- **No equity data**, so the most a country can reach is 90% coverage.
- **External debt is missing** for Malaysia, Poland and Saudi Arabia, and usable interest data is missing for China, India and Indonesia. Scores compare countries on slightly different sets of indicators.
- **Latest does not mean current.** Annual figures describe 2025 at best, and the IMF's latest completed years can still be estimates.
- **History uses revised data.** It is not what an investor would have seen at the time.
- **Verification checks copying and arithmetic, not truth.** `make verify` shows that the app matches its sources and follows its own method. It cannot show that a source is right or that the method is good.
- **Unemployment is modelled** and may not match national figures.

## Portfolio and scenarios

- **The weighted score ignores diversification.** It is an average, not portfolio risk.
- **The app does not know what you hold.** Each scenario assumes one asset type for everything, so scenario results cannot be compared like for like or added up.
- **Half the scenarios rest on assumed sensitivities.** Rates, sovereign credit and equities use round numbers chosen by judgement. The tilt is also judgement.
- **Measured does not mean stable.** The dollar slopes describe the last 60 months. Turkey's is −0.34 with a range that includes zero, because its currency was managed. It would be wrong to read that as protection from a strong dollar.
- **A peg scores zero until it breaks.** Saudi Arabia shows almost no loss in both currency scenarios.
- **The dollar index contains these currencies.** China and Mexico have large weights in it, so part of their measured sensitivity is built in.
- **The sovereign scenario hits China hardest**, because its public debt and deficit are high. It ignores that China owes little of its debt abroad.
- **Turkey's fuel imports look low** in the World Bank data (about 7% of goods imports), so its loss from higher fuel prices is probably understated. The cause has not been checked.
- **Worst falls mostly date from 2008.** They are not a limit on what could happen.

## Global conditions

- **They are context, not part of the score.** A rise in US yields affects every country at once, so it says little about which one is riskier.
- **The largest past rise is not a limit.** It only covers the years since 2006.

## Headlines and AI briefings

- **Headlines are a sample.** GDELT is searched by keyword, limited to a short list of publishers, and often refuses requests when busy. An empty list does not mean nothing happened.
- **Live headlines are unconfirmed.** During development GDELT refused or dropped every request made with the app's own search, so the filter has been tested on sample data only.
- **The date shown is when GDELT first saw the article**, not when it was published.
- **AI briefings have not been run against the live service.** They were tested with a stand-in that returns prepared replies, because a real call needs a paid account. Read your first few closely.
- **The AI check compares numbers, not meaning.** See [RISK_METHODOLOGY.md](RISK_METHODOLOGY.md#ai-briefings).

## The software

- Built for one user on one computer. There is no login, so do not put it on the public internet.
- Accessibility was checked with an automated scan and a few keyboard steps, not by people who use screen readers. Automated scans miss many problems.
- The sources can change without notice. The World Bank had already renamed its governance series when this was built.
