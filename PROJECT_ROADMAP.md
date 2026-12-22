# Project roadmap

## Minimum viable product

The MVP is done when a user can see where each of the ten countries ranks, open one, trace its score back to a dated and sourced number, and compare it with another. Everything else waits.

## Phase 1: Functional MVP (done)

- [x] World Bank, IMF and BIS providers with caching, retries and spacing
- [x] DuckDB store with source, date, unit and retrieval time on every value
- [x] Scoring with coverage, missing-data bounds and weight sensitivity
- [x] Overview, country, comparison and methodology pages
- [x] Unit tests for scoring, parsing and provider failure

## Phase 2: Portfolio analytics (done, except equity data)

- [x] Hypothetical country weights entered by hand, saved in the browser
- [x] Concentration (HHI, top three), regional exposure, exposure-weighted score and contributions
- [x] Six illustrative scenarios with editable, documented sensitivities
- [ ] Equity market data. Still open: needs a source whose terms permit this use

## Phase 3: AI and news (done, two live checks open)

- [x] Country-level geopolitical risk index, scored
- [x] Headlines with a link, publisher and date on every item
- [x] Optional AI briefings that may cite only numbers and headlines passed to them
- [x] Research report (print or PDF) and data export (CSV)
- [x] Global conditions from FRED, live and never stored
- [ ] Watch headlines arrive over several real refreshes, then tune `config/news.yaml`
- [ ] Read several real AI briefings against their sources

## Phase 4: Testing and refinement (done, except point-in-time data)

- [x] Scores recomputed by a second, separate implementation, in the tests and against live sources (`make verify`)
- [x] Tests for outages, damaged or locked data, simultaneous refreshes and missing series
- [x] Browser tests and automated accessibility scan
- [x] Security and performance review
- [x] Clear messages for common setup problems
- [ ] Point-in-time data, so history can be tested without hindsight. The geopolitical index already publishes its old editions. The other sources need a separate archive of past releases, so this is a project of its own
