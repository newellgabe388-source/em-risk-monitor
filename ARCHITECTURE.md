# Architecture

## The short version

```mermaid
flowchart LR
  WB[World Bank API] --> P
  IMF[IMF DataMapper API] --> P
  BIS[BIS statistics API] --> P
  P[Providers<br/>fetch + parse] --> S[(DuckDB<br/>one row per observation)]
  S --> D[Derive<br/>volatility, drawdown, real rate]
  D --> E[Scoring engine<br/>pure functions]
  C[config/*.yaml<br/>countries, weights, curves] --> P
  C --> E
  E --> A[FastAPI JSON]
  A --> U[React dashboard]
```

Data flows one way. A refresh writes the database, the API only reads it, and the browser only draws what the API returns. **No number is computed in the browser**, so every figure on screen can be reproduced from Python.

## Layout

| Path | Responsibility |
|---|---|
| `config/countries.yaml` | Country list and provider keys |
| `config/risk_model.yaml` | Weights, scoring curves, staleness limits |
| `config/scenarios.yaml` | Scenario defaults, limits and labels |
| `backend/app/providers/` | One file per data source: fetch and parse only |
| `backend/app/http.py` | Retries, back-off, request spacing, disk cache |
| `backend/app/store.py` | DuckDB schema, atomic refresh |
| `backend/app/derive.py` | Indicators calculated from raw series |
| `backend/app/scoring.py` | Risk maths. No I/O, no dates, no database |
| `backend/app/portfolio.py` | Concentration and weighted scores. Pure functions |
| `backend/app/scenarios.py` | Scenario maths. Pure functions |
| `backend/app/service.py` | Joins data, config and scoring into API answers |
| `backend/app/main.py` | HTTP routes and input validation |
| `backend/app/refresh.py` | Refresh command |
| `frontend/src/` | React dashboard |

## Decisions and trade-offs

**DuckDB, not PostgreSQL.** The dataset is under a million rows, has one writer and is read analytically. DuckDB is one file and needs no server. The cost is weak multi-user writing, which this app does not need. Move to PostgreSQL if several people must write at once.

**One long observations table.** Each row is one country, series and date, with its source, unit, retrieval time and projection flag. A wide table would be easier to eyeball, but would lose per-value provenance.

**A refresh builds a copy, then swaps it in.** The API never sees a half-finished refresh. If a provider fails, its last good rows stay, and the failure is recorded and shown.

**Scores are calculated on request, not stored.** Weights are adjustable, so stored scores would go stale. The full monthly history for all countries takes well under a second.

**Scoring is pure functions over arrays.** That lets the tests check it against arithmetic done by hand.

**The model is configuration.** Changing a weight or curve is a one-line YAML edit with a visible Git diff. The file is validated at start-up.

**Refresh is a command, with an optional timer.** Set `REFRESH_INTERVAL_HOURS` to refresh inside the server. There is deliberately no public refresh endpoint, so a browser cannot trigger outbound traffic.

**One process to run.** FastAPI serves the built dashboard. Vite's dev server is needed only to edit the interface.

**Recharts for charts, d3-geo for the map.** Recharts covers line and bar charts. The map is about 60 lines of SVG using bundled Natural Earth shapes, so it needs no tile server or API key. Plotly could do both but is several times larger to download.

**Portfolio weights live in the browser, not the database.** They are sent with each request and never stored by the server, though they do appear in its terminal log. That keeps the app free of user accounts. The cost is that weights do not follow you to another browser.

**Scenarios share four formulas.** Six scenarios in `scenarios.yaml` point at one of four calculation types. A new scenario of an existing type needs no code.

## Adding things

- **Country:** one line in `config/countries.yaml`, then refresh.
- **Indicator from an existing source:** a series entry in that provider, plus an entry in `risk_model.yaml`.
- **Scenario:** an entry in `config/scenarios.yaml` using an existing `kind`.
- **Source:** a new file in `providers/` with a `fetch(countries, http)` function that returns observations, registered in `providers/__init__.py`.

## Security

- No secrets are needed in Phase 1. Optional keys go in `.env`, which Git ignores.
- The server binds to `127.0.0.1` by default and has no login. Do not expose it to the internet as is.
- Query inputs are checked against the configured country and category lists. SQL is parameterised.
