# Project roadmap

## Minimum viable product

The MVP is done when a user can see where each market ranks, open one, trace its score back to a dated and sourced number, and compare it with another. Everything else waits.

## Phase 1: Functional MVP (done)

- [x] World Bank, IMF and BIS providers with caching, retries and spacing
- [x] DuckDB store with source, date, unit and retrieval time on every value
- [x] Scoring with coverage, missing-data bounds and weight sensitivity
- [x] Overview, country, comparison and methodology pages
- [x] Unit tests for scoring, parsing and provider failure

## Phase 2: Portfolio analytics (done)

- [x] Hypothetical country weights entered by hand, saved in the browser
- [x] Concentration (HHI, top three), regional exposure, exposure-weighted score and contributions
- [x] Six illustrative scenarios with editable, documented sensitivities
- [x] Equity market data, from fund filings that anyone may republish. See Phase 6

## Phase 3: AI and news (done, one live check open)

- [x] Country-level geopolitical risk index, scored
- [x] Headlines with a link, publisher and date on every item
- [x] Optional AI briefings that may cite only numbers and headlines passed to them
- [x] Research report (print or PDF) and data export (CSV)
- [x] Global conditions from FRED, live and never stored
- [x] Headlines for every market from GDELT's article lists, checked live in December 2026
- [ ] Read several real AI briefings against their sources

## Phase 4: Testing and refinement (done, except point-in-time data)

- [x] Scores recomputed by a second, separate implementation, in the tests and against live sources (`make verify`)
- [x] Tests for outages, damaged or locked data, simultaneous refreshes and missing series
- [x] Browser tests and automated accessibility scan
- [x] Security and performance review
- [x] Clear messages for common setup problems
- [ ] Point-in-time data, so history can be tested without hindsight. The geopolitical index already publishes its old editions. The other sources need a separate archive of past releases, so this is a project of its own

## Phase 5: Active monitoring and fund research

- [x] Automatic server downloads, visible update schedule and in-place refresh for open pages
- [x] BIS bulk downloads with an API fallback and independent checks against separate releases
- [x] Comparable 30-day score changes, drivers, factor heatmap and watchlist with explicit rules
- [x] Daily ECB currency performance and whole-fund effects in basis points and USD
- [x] Restricted demo configuration, preview and launch checklist
- [x] Interface redesign: summary sentences, map with ranking, one colour scale for risk, light and dark, phone and print layouts
- [ ] Read a week of headlines for each market, then tune the publishers and words in `config/news.yaml`. Start with Taiwan and South Africa, which have the fewest
- [ ] Review redistribution terms and run an external hosting and load test before sharing a hosted URL
- [ ] Archive successive data releases before evaluating historical alert performance
- [x] Distinguish currency from country exposures: CalPERS' shares and forward contracts by currency for June 30, 2026
- [ ] Model a hedge ratio for each currency in your own mix

## Phase 6: For a public equity team (done, December 24, 2026)

- [x] Taiwan on every page, with its own central bank, statistics bureau, finance ministry and stock exchange as sources
- [x] FTSE Russell's list of emerging markets as the default, MSCI's as a choice, both with document and date. Poland is outside the FTSE averages and keeps its history
- [x] Equity markets page: returns in dollars and local money, volatility, largest fall, Sharpe ratio, beta, value at risk, correlations. Separate from the score
- [x] CalPERS research mode: 6,047 disclosed securities with country and industry, concentration, volatility, tracking error from country weights, currencies and stress tests
- [x] Three portfolios with their status always in view: actual holdings, estimate, hypothetical
- [x] A market can be added without code. Tested with Thailand
- [ ] Add the markets that CalPERS holds and the monitor does not cover yet: the United Arab Emirates, Thailand, Qatar and the Philippines, together 6% of its disclosed emerging market shares
- [ ] Import the list for June 30, 2026 when CalPERS publishes its next Annual Investment Report
- [ ] Compare `config/classifications.yaml` with MSCI's announcement in June and FTSE Russell's in the autumn of 2027
- [ ] Study what the score would look like with share prices in it, before connecting them
- [ ] Measure what CalPERS holds inside a country, for example with one fund for each industry
