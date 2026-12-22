# Architecture

## The short version

```mermaid
flowchart LR
  WB[World Bank API] --> P
  IMF[IMF DataMapper API] --> P
  BIS[BIS statistics API] --> P
  GPR[Geopolitical Risk Index] --> P
  GD[GDELT headlines] --> P
  P[Providers<br/>fetch + parse] --> S[(DuckDB<br/>one row per observation)]
  S --> D[Derive<br/>volatility, drawdown, real rate]
  D --> E[Scoring engine<br/>pure functions]
  C[config/*.yaml<br/>countries, weights, curves] --> P
  C --> E
  E --> A[FastAPI JSON]
  A --> U[React dashboard]
  FR[FRED API] -.->|live, never stored| A
  A --> F[Numbered facts] --> AI[Optional AI model] --> K[Source check] --> U
```

Data flows one way. A refresh writes the database, the API only reads it, and the browser only draws what the API returns. **No number is computed in the browser**, so every figure on screen can be reproduced from Python.

## Layout

| Path | Responsibility |
|---|---|
| `config/countries.yaml` | Country list and provider keys |
| `config/risk_model.yaml` | Weights, scoring curves, staleness limits |
| `config/scenarios.yaml` | Scenario defaults, limits and labels |
| `config/news.yaml` | Publishers, search names and topics for headlines |
| `backend/app/providers/` | One file per data source: fetch and parse only |
| `backend/app/http.py` | Retries, back-off, request spacing, disk cache |
| `backend/app/store.py` | DuckDB schema, atomic refresh |
| `backend/app/derive.py` | Indicators calculated from raw series |
| `backend/app/scoring.py` | Risk maths. No I/O, no dates, no database |
| `backend/app/portfolio.py` | Concentration and weighted scores. Pure functions |
| `backend/app/scenarios.py` | Scenario maths. Pure functions |
| `backend/app/facts.py` | Results as numbered, sourced sentences. Pure functions |
| `backend/app/assistant.py` | Optional AI briefing, its source check and its cache |
| `backend/app/service.py` | Joins data, config and scoring into API answers |
| `backend/app/main.py` | HTTP routes and input validation |
| `backend/app/refresh.py` | Refresh command |
| `backend/app/verify.py` | Recomputes today's scores from fresh downloads, with none of the scoring code |
| `frontend/browser-tests/` | Tests in a real browser |
| `frontend/src/` | React dashboard |

## Decisions and trade-offs

**DuckDB, not PostgreSQL.** The dataset is under a million rows, has one writer and is read analytically. DuckDB is one file and needs no server. The cost is weak multi-user writing, which this app does not need. Move to PostgreSQL if several people must write at once.

**One long observations table.** Each row is one country, series and date, with its source, unit, retrieval time and projection flag. A wide table would be easier to eyeball, but would lose per-value provenance.

**A refresh builds a copy, then swaps it in.** The API never sees a half-finished refresh. If a provider fails, its last good rows stay, and the failure is recorded and shown.

**Scores are calculated on request, not stored.** Weights are adjustable, so stored scores would go stale. The full monthly history for all countries takes well under a second.

**Scoring is pure functions over arrays.** That lets the tests check it against arithmetic done by hand.

**The maths exists twice.** `verify.py` repeats every calculation in plain Python and does not import the scoring code or the providers. A test compares the two on synthetic data with series removed at random, and `make verify` compares them on fresh downloads. The cost is that a change to the method must be made in both places. That is the point: a slip in one is caught by the other. It cannot catch a method that is wrong in both.

**The model is configuration.** Changing a weight or curve is a one-line YAML edit with a visible Git diff. The file is validated at start-up.

**Refresh is a command, with an optional timer.** Set `REFRESH_INTERVAL_HOURS` to refresh inside the server. There is deliberately no public refresh endpoint, so a browser cannot trigger a download of everything.

**FRED is the one source that is not stored.** Its terms forbid storing, caching or adding its data to a database, and restrict AI use. So it bypasses the cache and database, is fetched for each page view, and never reaches the scores, the CSV export or the AI facts. The cost is that the panel is empty when FRED is unreachable. If US yields should ever feed a score, take them from the original publisher under its own terms.

**One process to run.** FastAPI serves the built dashboard. Vite's dev server is needed only to edit the interface.

**Recharts for charts, d3-geo for the map.** Recharts covers line and bar charts. The map is about 60 lines of SVG using bundled Natural Earth shapes, so it needs no tile server or API key. Plotly could do both but is several times larger to download.

**Portfolio weights live in the browser, not the database.** They are sent with each request and never stored by the server, though they do appear in its terminal log. That keeps the app free of user accounts. The cost is that weights do not follow you to another browser.

**Scenarios share four formulas.** Six scenarios in `scenarios.yaml` point at one of four calculation types. A new scenario of an existing type needs no code.

**The AI writes sentences and software decides which ones appear.** Asking a model not to invent figures is not a control. Checking each number against the facts it cites is. The cost is that some good sentences are lost, for example ones with a correct calculation.

**The AI gets facts, not tools.** It cannot search or read the database. That makes a briefing reproducible: the same facts give the stored briefing again, at no cost.

**One AI provider, isolated in one function.** The model is a setting (`AI_MODEL`). Another provider means rewriting `make_client` and `_ask` in `assistant.py`; the facts, check and cache stay. Supporting several from the start would have added code nobody here uses.

**The report is a web page with print styles.** The browser makes the PDF. That avoids a second layout and a PDF library, and any other page can be printed too.

**Headlines sit in their own table.** They are not measurements, so they are kept away from the scoring data.

## Adding things

- **Country:** one line in `config/countries.yaml` and one under `names` in `config/news.yaml`, then refresh.
- **Indicator from an existing source:** a series entry in that provider, plus an entry in `risk_model.yaml`.
- **Scenario:** an entry in `config/scenarios.yaml` using an existing `kind`.
- **Source:** a new file in `providers/` with a `fetch(countries, http)` function that returns observations, registered in `providers/__init__.py`.

## Security

- No secrets are needed. An optional AI key goes in `.env`, which Git ignores, and is never sent to the browser.
- The FRED key stays on the server. FRED requires it in the web address, so error messages never include addresses and address logging is switched off.
- Writing a briefing can cost money, so that request, like the FRED one, needs a header that other websites cannot send.
- Headlines are outside text. Only `http` and `https` links from listed publishers are kept, and the AI is told to treat them as data.
- The server listens on `127.0.0.1` only and has no login. Do not expose it to the internet as is.
- It answers only to the names `127.0.0.1` and `localhost`. Otherwise a website could point its own name at your computer and use the app through your browser.
- A content security policy lets pages run only this app's own code. FastAPI's `/docs` page is off because it loads code from another site.
- Query inputs are checked against the configured country and category lists. SQL is parameterised.
- On 22 December 2026, `pip-audit` and `npm audit` found no known vulnerabilities in the packages used.

## Speed

Measured on 22 December 2026 with real data: the first page takes about 2 seconds after a start or refresh, while the history is calculated. After that, every request takes 0.1 seconds or less. A page loads about 140 KB of compressed code, plus about 115 KB on pages with line charts. Nothing here needed optimising.
