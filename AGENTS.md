# Notes for coding agents

Read [ARCHITECTURE.md](ARCHITECTURE.md) and [RISK_METHODOLOGY.md](RISK_METHODOLOGY.md) first.

## Commands

- `make check` runs the tests and the type-check. Run it before finishing.
- `make browser-test` opens every page in a browser, on synthetic data. Run it after interface changes.
- `make verify` checks real scores against fresh downloads. Run it after changes to data or scoring.
- `make refresh`, then `make run`, for real data on port 8000. `make headlines` collects headlines by hand.
- `make calpers` reads CalPERS' annual list of securities again. It is needed once a year, or after a change to `calpers/mapping.yaml`.
- For interface work without network, write synthetic data to a scratch folder and start the server with the same `DATA_DIR`:
  `cd backend && DATA_DIR=/tmp/em-demo ../.venv/bin/python -m tests.synthetic`
- Do not run the build and the tests at the same time: the build empties the folder the server reads.

## Rules

1. **Never invent data.** No placeholder values, and no filled gaps. Missing stays missing and visible.
2. Synthetic data lives only in `backend/tests/` and its source starts with `DEMO`.
3. Never score a projection.
4. All calculation happens in Python. The browser only formats. Sentences with numbers come from Python too: the top of each page from `summary.py`, what a portfolio rests on from `mixes.py`, Taiwan's panel from `spotlight.py`. Notes beside CalPERS' figures are in `calpers/disclosures.yaml`.
5. `scoring.py`, `equity.py`, `shares.py`, `portfolio.py`, `mixes.py`, `calpers.py`, `scenarios.py`, `spotlight.py`, `facts.py`, `summary.py` and `headlines.Rules` stay pure: no files, database or clock.
6. Weights and curves change only in `config/risk_model.yaml` (scenarios: `config/scenarios.yaml`), with `RISK_METHODOLOGY.md` updated in the same commit. A test compares the two.
7. Every new calculation needs a test whose expected value was worked out by hand.
8. `verify.py` repeats the maths on purpose. Change it separately, and never make it import the code it checks.
9. Headlines and AI text never affect a score. AI text is shown only after `assistant.check`, and tests never call a real provider.
10. Keys go in `.env` and never in code. The app must work without any.
11. FRED data is never stored, cached, scored, exported or given to an AI, because its terms forbid it. See `providers/fred.py`. Nasdaq's daily indexes come through FRED, are for personal use, and never appear on a public host.
12. Do not describe the project as affiliated with, or based on, CalPERS' internal systems. Do not use its logo.
13. The three portfolios are never mixed. Each keeps its status on every page: "Actual holdings, published by CalPERS", "Estimate, not CalPERS' holdings", "Hypothetical". Never show countries for CalPERS' four emerging market portfolios, and never combine its figures from different dates.
14. A figure copied from a report needs its document, page and date, and the total it must add up to if the report prints one.
15. Share prices stay out of the score (`equity_vol` and `equity_drawdown` are not connected). Which markets count as emerging never changes a score. To change either, first study the effect and document it.
16. No code names a market, except a provider that serves only one, `spotlight.py`, and the lines a chart shows first. Everything else reads `config/`.

## Interface

- **Colour means risk.** Use a band colour only for a score. Changes use `text-worse` and `text-better`, chart lines use `series-1` to `series-4`, and links and buttons use `accent`. Never show a status by colour alone.
- Band names and limits come from the API through `Bands` in `ui.tsx`. Do not write 25, 40 or 55 into a component.
- Say what a number means in plain words. No abbreviation without its name nearby.
- Use straight quotes and apostrophes in interface text.
- Colours and text sizes live in `index.css`, for light, dark and paper. Base and component styles sit in layers so that utility classes win. Use `text-note` for small text: pixel sizes do not shrink on paper.
- After a visual change, look at the page in light, dark, at phone width and in print preview. The browser tests check overflow and contrast, not whether it looks right.

## Traps

- The server refuses host names other than `127.0.0.1` and `localhost`, so `TestClient` needs `base_url="http://127.0.0.1"`.
- The `anthropic` package uses `httpx2`, not `httpx`. The providers use `httpx`. Do not mix them.
- GDELT reports errors as plain text with HTTP 200, and its search refuses most requests. Do not add retries: each one makes it refuse for longer.
- Put wide tables in `Scroll` from `ui.tsx`. It adds the keyboard access and the `relative` wrapper that `sr-only` text needs.
- World Bank errors arrive with HTTP 200 and a `message` body. An empty country list returns the whole world, and Taiwan's code is blank.
- The SEC refuses `curl` and answers the app's own name. A filed document never changes, so it is cached for good. A share fund's filing can be 8 MB, so its returns are read from the first part only.
- The Taiwan Stock Exchange allows automated downloads only from the addresses on the government's open data platform. Do not add a date to them.
- `store.save` replaces a series of a country only if the provider returned it. A country that leaves the index fund therefore keeps its old weight, so read the weights through `Service.fund_rows()`.
- Inside `{...}` YAML ends a text without quotes at a comma. `config.read` reports it, and quotes fix it.
- `ElementTree.iter()` does not understand `{*}`. Use `iterfind(".//{*}name")`.
- Run scratch scripts with `python -P`. Otherwise a file next to them that has the name of a library, such as `h2.py`, is imported in its place.
- The IMF API ignores country codes in the path and returns every country.
- React effects must not return the result of `window.scrollTo`: it can be a promise, which crashes the app.
- `useHoldings().request()` returns null until the market list has loaded and when no weight is valid. Pass that null to `useApi`, or the server answers 422.
- Stored times are in UTC, and scores are dated by the computer's own clock. Use `local_day` in `service.py` to turn one into the other.
- A saved headline makes every open page reload, so `headlines.collect` writes only when there is something new. Its own state is in `data/headlines.json`.
- Tailwind drops theme colours it cannot see in the source, so `index.css` uses `@theme static`.
