# Notes for coding agents

Read [ARCHITECTURE.md](ARCHITECTURE.md) and [RISK_METHODOLOGY.md](RISK_METHODOLOGY.md) first.

## Commands

- `make check` runs the tests and the type-check. Run it before finishing.
- `make browser-test` opens every page in a browser, on synthetic data. Run it after interface changes.
- `make verify` checks real scores against fresh downloads. Run it after changes to data or scoring.
- `make refresh`, then `make run`, for real data on port 8000.
- For interface work without network, write synthetic data to a scratch folder and start the server with the same `DATA_DIR`:
  `cd backend && DATA_DIR=/tmp/em-demo ../.venv/bin/python -m tests.synthetic`
- Do not run the build and the tests at the same time: the build empties the folder the server reads.

## Rules

1. **Never invent data.** No placeholder values, and no filled gaps. Missing stays missing and visible.
2. Synthetic data lives only in `backend/tests/` and its source starts with `DEMO`.
3. Never score a projection.
4. All calculation happens in Python. The browser only formats.
5. `scoring.py`, `portfolio.py`, `scenarios.py` and `facts.py` stay pure: no files, database or clock.
6. Weights and curves change only in `config/risk_model.yaml` (scenarios: `config/scenarios.yaml`), with `RISK_METHODOLOGY.md` updated in the same commit. A test compares the two.
7. Every new calculation needs a test whose expected value was worked out by hand.
8. `verify.py` repeats the maths on purpose. Change it separately, and never make it import the code it checks.
9. Headlines and AI text never affect a score. AI text is shown only after `assistant.check`, and tests never call a real provider.
10. Keys go in `.env` and never in code. The app must work without any.
11. FRED data is never stored, cached, scored, exported or given to an AI, because its terms forbid it. See `providers/fred.py`.
12. Do not describe the project as affiliated with, or based on, CalPERS' internal systems.

## Traps

- The server refuses host names other than `127.0.0.1` and `localhost`, so `TestClient` needs `base_url="http://127.0.0.1"`.
- The `anthropic` package uses `httpx2`, not `httpx`. The providers use `httpx`. Do not mix them.
- GDELT reports errors as plain text with HTTP 200.
- Put wide tables in `Scroll` from `ui.tsx`. It adds the keyboard access and the `relative` wrapper that `sr-only` text needs.
- World Bank errors arrive with HTTP 200 and a `message` body.
- The IMF API ignores country codes in the path and returns every country.
- React effects must not return the result of `window.scrollTo`: it can be a promise, which crashes the app.
- Tailwind drops theme colours it cannot see in the source, so `index.css` uses `@theme static`.
