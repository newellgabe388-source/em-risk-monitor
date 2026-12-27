# Architecture

## The short version

```mermaid
flowchart LR
  WB[World Bank, IMF, BIS,<br/>Geopolitical Risk Index] --> P
  TW[Taiwan's public agencies] --> P
  EX[ECB, SEC fund filings,<br/>US Treasury] --> P
  GD[GDELT] --> H[Headline rules]
  P[Providers<br/>fetch + parse] --> S[(DuckDB<br/>one row per observation)]
  H --> S
  S --> D[Derive<br/>volatility, drawdown, real rate]
  D --> E[Scoring engine<br/>pure functions]
  S --> Q[Share market measures<br/>pure functions]
  CP[calpers/<br/>disclosed holdings and figures] --> X[Portfolio and scenarios<br/>pure functions]
  E --> X
  Q --> X
  C[config/*.yaml<br/>markets, lists, weights, curves, funds] --> P
  C --> E
  C --> X
  E --> T[Summary sentences]
  Q --> T
  X --> T
  T --> A[FastAPI JSON]
  A --> U[React dashboard]
  FR[FRED API] -.->|live, never stored| A
  A --> F[Numbered facts] --> AI[Optional AI model] --> K[Source check] --> U
```

Data flows one way. A refresh writes the database, the API only reads it, and the browser only draws what the API returns. **No figure is computed in the browser**, and the summary sentences are written in Python too, so everything on screen can be reproduced and tested there.

Share market measures do not reach the scoring engine. That separation is a decision, explained in [RISK_METHODOLOGY.md](RISK_METHODOLOGY.md#step-3-weight-and-combine).

## Layout

| Path | Responsibility |
|---|---|
| `config/countries.yaml` | Covered markets, provider keys, and other sources where the usual one has a gap |
| `config/classifications.yaml` | Which markets FTSE Russell and MSCI call emerging, with document and date |
| `config/risk_model.yaml` | Weights, scoring curves, staleness limits |
| `config/equity.yaml` | The fund and the index that stand for each share market |
| `config/scenarios.yaml` | Scenario defaults, limits and labels |
| `config/news.yaml` | Publishers, search names and topics for headlines |
| `config/places.yaml` | Names of countries outside the monitor, for funds and CalPERS' list |
| `calpers/disclosures.yaml` | Figures that CalPERS has published, each with document, page and date |
| `calpers/mapping.yaml` | How each security gets a country and an industry |
| `calpers/*.csv` | The list of securities with countries, and the index fund for comparison. Written by `make calpers` |
| `backend/app/config.py` | Loads all of these files and refuses to start if one has a mistake |
| `backend/app/providers/` | One file per data source: fetch and parse only |
| `backend/app/http.py` | Retries, back-off, request spacing, disk cache |
| `backend/app/store.py` | DuckDB schema, atomic refresh |
| `backend/app/derive.py` | Indicators calculated from raw series |
| `backend/app/monitor.py` | Matched 30-day changes, the rules that flag a market, currency returns and comparable history |
| `backend/app/scoring.py` | Risk maths. No I/O, no dates, no database |
| `backend/app/equity.py` | Share market maths: returns, volatility, falls, beta, value at risk, risk contributions. Pure functions |
| `backend/app/shares.py` | What the Equity markets page shows, from either set of data. Pure functions |
| `backend/app/spotlight.py` | The extra panel for Taiwan. Pure functions |
| `backend/app/portfolio.py` | Concentration and weighted scores. Pure functions |
| `backend/app/mixes.py` | The three portfolios, and the source, date and status that every answer carries. Pure functions |
| `backend/app/calpers.py` | CalPERS' shares by country, industry, company and currency. Pure functions |
| `backend/app/calpers_import.py` | `make calpers`: reads the PDF and matches each line with fund filings |
| `backend/app/scenarios.py` | Scenario maths. Pure functions |
| `backend/app/summary.py` | The sentences at the top of each page. Pure functions |
| `backend/app/headlines.py` | Which headlines are kept, and when GDELT is asked for more |
| `backend/app/facts.py` | Results as numbered, sourced sentences. Pure functions |
| `backend/app/assistant.py` | Optional AI briefing, its source check and its cache |
| `backend/app/service.py` | Joins data, config and maths into API answers |
| `backend/app/main.py` | HTTP routes and input validation |
| `backend/app/refresh.py` | Refresh command |
| `backend/app/verify.py` | Recomputes scores, currency moves and share market measures from fresh downloads, with none of the app's maths |
| `frontend/browser-tests/` | Tests in a real browser |
| `frontend/src/` | React dashboard. One file per page, plus the shared parts below |
| `frontend/src/index.css` | Every colour and text size, for light, dark and paper |
| `frontend/src/ui.tsx` | Number formats, risk bands and the building blocks of a page |
| `frontend/src/weights.tsx` | The visitor's weights and choice of list, shared by all pages |
| `frontend/src/holdings.tsx` | The chosen portfolio, the visitor's own mix, and the label that says what a result rests on |
| `frontend/src/live.tsx` | The status check that reloads open pages |

## Decisions and trade-offs

**DuckDB, not PostgreSQL.** The dataset is under a million rows, has one writer and is read analytically. DuckDB is one file and needs no server. The cost is weak multi-user writing, which this app does not need. Move to PostgreSQL if several people must write at once.

**One long observations table.** Each row is one country, series and date, with its source, unit, retrieval time and projection flag. A wide table would be easier to eyeball, but would lose per-value provenance.

**A refresh builds a copy, then swaps it in.** The API never sees a half-finished refresh. If a provider fails, its last good rows stay, and the failure is recorded and shown.

**Scores are calculated on request, not stored.** Weights are adjustable, so stored scores would go stale. The full monthly history for all countries takes well under a second.

**The maths is pure functions over arrays.** That lets the tests check it against arithmetic done by hand.

**The maths exists twice.** `verify.py` repeats every calculation in plain Python and does not import the scoring code, the share market code or the providers. A test compares the two on synthetic data with series removed at random, and `make verify` compares them on fresh downloads. The cost is that a change to the method must be made in both places. That is the point: a slip in one is caught by the other. It cannot catch a method that is wrong in both.

**The model is configuration.** Changing a weight or curve is a one-line YAML edit with a visible Git diff. All settings are checked together at start-up, and a mistake is reported in one sentence that names the file.

**A list decides what counts as emerging, not the code.** Index providers disagree and change their minds once a year. So every average, rank and flag asks the chosen list in `classifications.yaml`, and a score never does. That keeps Poland's page and history intact while it is outside the FTSE averages.

**A market can bring its own sources.** Every series has a usual provider. An entry in `countries.yaml` can name another one for a single market, or `none` for a gap that nobody fills. Taiwan needs this for most of its series. The alternative was a special case in each provider.

**Share markets rest on fund filings, not on a price feed.** Free price feeds do not permit publication, and index data is licensed. US funds must report their monthly returns to the regulator, and anyone may republish those reports. The cost is a delay of one to four months, and a fund in place of the market. The daily view fills that gap for the owner's own use and is never stored or shown on a public copy.

**Three portfolios, one calculation.** CalPERS' shares, the index fund and the visitor's mix all become a list of weights in `mixes.py`, and the same code works out the results. What differs is where the weights come from. So every answer carries a `basis` with its status, source, date, assumptions and gaps, and the pages print it. An estimate cannot lose its label on the way to the screen.

**CalPERS' list is prepared ahead.** Reading the PDF and matching 6,047 lines downloads about 150 MB and takes minutes. `make calpers` does it once a year and writes two files that belong to the project. The dashboard reads only those, so it does not need the PDF library. At the start it compares their sum with the total that CalPERS prints.

**One server, two timers.** A single process downloads score data every six hours by default and headlines every 15 minutes. Zero or blank disables both timers. They check the wall clock at least once a minute while awake to catch up once after sleep. A complete score download failure triggers a retry after 15 minutes, doubling up to the normal interval. Manual and scheduled downloads bypass the response cache except for immutable filings. The optional macOS LaunchAgent starts this same server at login and keeps it running.

**Open pages.** The health endpoint exposes a database revision, a separate revision for live feeds and the schedule. Visible tabs poll every minute, on reconnect and on return to the tab. A database change reloads stored analysis in place. The live revision changes on a new local day or a completed scheduled download. This refreshes the optional FRED panels without fetching them for every new headline. Page visits, explicit checks and recovery from a failed health check also request the live data. The health endpoint itself never contacts a provider.

**The first download saves twice.** The scores need about a minute, the fund filings several. So the scores are saved first and the dashboard can open.

**Exchange rates have two jobs.** The BIS supplies the longer history for scores and scenarios. Daily ECB rates, and the central bank's for Taiwan, provide the near-term monitor and its effect on a fund. No series is spliced or substituted across providers. The independent verifier checks the BIS via its API, falling back to a separate flat file if needed.

**FRED is the one source that is not stored.** Its terms forbid storing, caching or adding its data to a database, and restrict AI use. So it bypasses the cache and database, is fetched for each page view, and never reaches the scores, the CSV export or the AI facts. The cost is that its panels are empty when FRED is unreachable. If US yields should ever feed a score, take them from the original publisher under its own terms.

**One process to run.** FastAPI serves the built dashboard. Vite's dev server is needed only to edit the interface.

**Recharts for line charts, d3-geo for the map, plain HTML for the rest.** The map is a small SVG drawn from bundled Natural Earth shapes, so it needs no tile server or API key. Bars, dots, scales and the correlation table are styled HTML elements. Plotly could draw everything but is several times larger to download.

**Colour means risk.** The four bands run from blue through amber and orange to dark red, on every page. Links, buttons and single chart lines use a darker blue, and countries in a comparison get colours that no band uses. The bands stay apart for readers with colour-vision deficiency, and no status is shown by colour alone. The page takes the band limits from the API, so changing them in `risk_model.yaml` changes every chart.

**Portfolio inputs remain browser preferences.** A new visitor sees CalPERS' disclosed shares, and "Your own mix" starts with a labelled example, so no page starts empty. The dashboard sends hypothetical allocations and fund size in JSON POST bodies for calculation. The app does not save them. API responses carry `Cache-Control: no-store` and the app disables Uvicorn access logs. The legacy GET routes accept query parameters, which can appear in external logs. Use POST for fund inputs.

**Scenarios share a few formulas.** Nine scenarios in `scenarios.yaml` point at one of seven calculation types. A new scenario of an existing type needs no code. Each names the kind of asset it is about, so holdings known to be shares skip the tests for bonds.

**The AI writes sentences and software decides which ones appear.** Asking a model not to invent figures is not a control. Checking each number against the facts it cites is. The cost is that some good sentences are lost, for example ones with a correct calculation.

**The AI gets facts, not tools.** It cannot search or read the database. That makes a briefing reproducible: the same facts give the stored briefing again, at no cost.

**One AI provider, isolated in one function.** The model is a setting (`AI_MODEL`). Another provider means rewriting `make_client` and `_ask` in `assistant.py`; the facts, check and cache stay. Supporting several from the start would have added code nobody here uses.

**The report is a web page with print styles.** The browser makes the PDF. That avoids a second layout and a PDF library, and any other page can be printed too.

**Headlines have their own table, timer and rules.** They are not measurements, so they are kept away from the scoring data. GDELT's search answers only a few requests, too few to cover every market. So the app reads GDELT's article lists, which have no such limit, and picks out the matches itself. It also tries one search at a time, for the country that has waited longest. Each refusal doubles the wait, from 30 minutes up to 16 hours. The cost is about 120 MB of downloads a day. The rules in `news.yaml` are applied again whenever headlines are shown, so after a restart an edit also changes which stored headlines appear.

## Adding things

- **Market:** no code. The steps are in [README.md](README.md#add-a-market).
- **Another index provider's list:** an entry in `config/classifications.yaml`, and a benchmark fund for it in `config/equity.yaml`.
- **Indicator from an existing source:** a series entry in that provider, plus an entry in `risk_model.yaml`.
- **Scenario:** an entry in `config/scenarios.yaml` using an existing `kind`.
- **Source:** a new file in `providers/` with a `NAME` and a `fetch(countries, http)` function that returns observations and errors, registered in `providers/__init__.py`. If it serves one market only, it also has `ONLY`.
- **Extra panel for one market,** like Taiwan's: a function in `spotlight.py`.
- **CalPERS' next annual report:** the steps are at the top of `calpers/mapping.yaml`. Copy the new figures into `disclosures.yaml`.

## Security

- No secrets are needed. An optional AI key goes in `.env`, which Git ignores, and is never sent to the browser.
- The FRED key stays on the server. FRED requires it in the web address, so error messages never include addresses and address logging is switched off.
- Writing a briefing can cost money, and FRED limits requests. So these routes, among them the daily share indexes, need a header that other websites cannot send.
- Headlines are outside text. Only `http` and `https` links from listed publishers are kept, and the AI is told to treat them as data.
- The server listens on `127.0.0.1` and has no login. Local mode trusts only loopback names. Setting one exact `PUBLIC_HOST` also enables the [restricted demo configuration](docs/PUBLIC_DEMO.md), which excludes cached AI output, AI calls, all FRED data, Nasdaq's indexes included, and raw provider errors. Use a separate instance behind a rate-limited HTTPS proxy.
- A content security policy lets pages run only this app's own code. FastAPI's `/docs` page is off because it loads code from another site.
- Query inputs are checked against the configured country and category lists. SQL is parameterised.
- On December 24, 2026, `pip-audit` and `npm audit` found no known vulnerabilities in the packages that the dashboard uses. The PDF library for `make calpers` brings in Pillow 13.0.0, which has one without a fix so far (CVE-2026-137940, a crash when images are divided). The importer reads only text and never runs that code.

## Speed

Measured on December 24, 2026 with real data: the first page takes about 0.3 seconds after a start or refresh, while the history is calculated. After that, every request takes 0.1 seconds or less. A page loads about 170 KB of compressed code and a 27 KB font, plus about 120 KB on pages with line charts. Nothing here needed optimising.
