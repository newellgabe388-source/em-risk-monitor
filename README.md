# Emerging Markets Risk Monitor

A country risk research tool for ten emerging markets. It turns public data from the World Bank, IMF, BIS and the Geopolitical Risk Index into a transparent 0–100 risk score, and lets you trace every point of that score back to a dated, sourced number.

Independent educational project. It is not affiliated with CalPERS or any other institution, does not reproduce anyone's internal system, and is not investment advice.

## Run it

You need Python 3.11+ and Node.js 20.19+. No API keys.

```bash
make setup
```
```bash
make refresh
```
```bash
make run
```

Then open http://127.0.0.1:8000. `make refresh` takes about two minutes the first time.

<details><summary>Without <code>make</code> (Windows)</summary>

```
python -m venv .venv
.venv\Scripts\pip install -r backend\requirements.txt
cd frontend
npm ci
npm run build
cd ..\backend
..\.venv\Scripts\python -m app.refresh
..\.venv\Scripts\python -m app.main
```
</details>

To edit the interface with live reload, keep `make run` going and run `npm run dev` in `frontend/`.

## What it does

| Page | Question it answers |
|---|---|
| Overview | Which countries carry the most measured risk, how sure are we, and what changed? |
| Country | Why is this score what it is? Every indicator, value, date, source and contribution |
| Report | One country on paper: scores, drivers, evidence with sources, and limits. Print it, save it as PDF, or download the data |
| Compare | How do two to four countries differ, now and over time? Do their currencies move together? |
| Portfolio | Given hypothetical weights, how concentrated is the mix, and where does its measured risk come from? |
| Scenarios | How might the mix respond to six hypothetical events, and which of those answers rest on data? |
| Methodology | How is the score built, and does the ranking survive different weights or a different method? |

What is left to do is in [PROJECT_ROADMAP.md](PROJECT_ROADMAP.md).

## Update automatically

Copy `.env.example` to `.env`, set `REFRESH_INTERVAL_HOURS=24` and restart the app. It then refreshes when it starts and once a day while it runs. Reload the page to see new numbers.

## Global conditions from FRED

Optional. The Overview then shows the federal funds rate, the US 10-year yield, the US 10-year real yield and the oil price. Two scenarios also show how large past moves were.

1. Get a free key at https://fred.stlouisfed.org/docs/api/api_key.html
2. Put it in `.env` as `FRED_API_KEY=your-key`, with no quotes.
3. Restart the app.

FRED's terms do not allow its data to be stored, so the app fetches it each time the page opens and keeps nothing. By using this panel you accept the [FRED® API Terms of Use](https://fred.stlouisfed.org/docs/api/terms_of_use.html). This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.

## Optional AI briefings

The app is complete without this. With it, each country page gets a button that writes a short briefing from that page's sourced facts. It is billed to your own Claude Console account, which is separate from a claude.ai subscription. Nothing is sent until you press the button, and your portfolio weights are never sent.

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

To use a key instead, copy `.env.example` to `.env` and fill in `ANTHROPIC_API_KEY`. Restart the app either way. The provider keeps requests for 30 days with the default model. How sentences are checked is in [RISK_METHODOLOGY.md](RISK_METHODOLOGY.md#ai-briefings).

## How incomplete data is handled

Nothing is estimated or filled in. Missing indicators drop out, the rest are re-weighted, and every score shows its coverage and how far the missing data could move it. Too little data means no score. Details are in [RISK_METHODOLOGY.md](RISK_METHODOLOGY.md).

Every value has a status. **Delayed** is daily or monthly data published with a lag, **historical** is annual data, and **stale**, **missing** and **not connected** values are never scored. No score uses a live feed, so no indicator is labelled live. FRED figures are fetched live, but they are daily values published with a delay. **Demonstration** marks synthetic test data and triggers a banner on every page.

## Where an institution might use something like this

- A first screen: where should analysts spend time this month?
- A common starting point for a discussion between asset classes that hold the same country risk.
- A check on concentration, and a prompt for "what would hurt all of these at once?"

It would not be used alone to size a position or set a limit.

## Documents

[Architecture](ARCHITECTURE.md) · [Risk methodology](RISK_METHODOLOGY.md) · [Data sources](DATA_SOURCES.md) · [Limitations](LIMITATIONS.md) · [Roadmap](PROJECT_ROADMAP.md) · [Interview notes](INTERVIEW_NOTES.md) · [Notes for coding agents](AGENTS.md)

## Tests

Unit tests and the type-check, on synthetic data:

```bash
make check
```

Every page in a real browser, at desktop and phone size, with an accessibility scan. Download the test browser once with `cd frontend && npx playwright install chromium`, then:

```bash
make browser-test
```

Today's real numbers. This downloads them again, recomputes every score with separate code and compares the two. It takes about half a minute and changes nothing:

```bash
make verify
```

On Windows without `make`, use `..\.venv\Scripts\python -m app.verify` from `backend`.

## Troubleshooting

| What you see | What to do |
|---|---|
| "This needs Python 3.11 or newer" | Install it from https://www.python.org/downloads/ and open a new terminal. If a `.venv` folder is already there, delete it. Run `make setup` again |
| "Setup has not finished" | Run `make setup` and read its last lines if it stops early |
| "Port 8000 is already in use" | The app is probably running already: open http://127.0.0.1:8000. If not, run `PORT=8001 make run` |
| "The data file is damaged" | Delete `data/monitor.duckdb`, then run `make refresh`. Everything in it can be downloaded again, except older headlines |
| "Invalid host header" | Open the app at `127.0.0.1` or `localhost`. Other names are refused on purpose |
| A source is marked as failed | The last good values are still shown. Run `make refresh` again later |
