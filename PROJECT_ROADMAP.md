# Project roadmap

## Minimum viable product

The MVP is done when a user can see where each of the ten countries ranks, open one, trace its score back to a dated and sourced number, and compare it with another. Everything else waits.

## Phase 1: Functional MVP

- [ ] World Bank, IMF and BIS providers with caching, retries and spacing
- [ ] DuckDB store with source, date, unit and retrieval time on every value
- [ ] Scoring with coverage, missing-data bounds and weight sensitivity
- [ ] Overview, country, comparison and methodology pages
- [ ] Unit tests for scoring, parsing and provider failure

## Phase 2: Portfolio analytics

- [ ] Hypothetical country weights entered by hand, saved in the browser
- [ ] Concentration (HHI, top three), regional exposure, exposure-weighted score and contributions
- [ ] Six illustrative scenarios with editable, documented sensitivities
- [ ] Equity market data. Needs a source whose terms permit this use

## Phase 3: AI and news

- [ ] News and event feed, with a link and date on every item
- [ ] Country-level geopolitical risk index
- [ ] Optional AI briefings that may cite only numbers and articles passed to them
- [ ] Research report export

## Phase 4: Testing and refinement

- [ ] Browser tests and accessibility review
- [ ] Security and performance review
- [ ] Point-in-time data, so history can be tested without hindsight
