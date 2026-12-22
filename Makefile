.PHONY: setup ready refresh run verify test check browser-test
PY = ../.venv/bin/python

setup:            ## install everything and build the dashboard
	@python3 -c "import sys; sys.exit(sys.version_info < (3, 11))" || { echo "This needs Python 3.11 or newer. Get it from https://www.python.org/downloads/ and see Troubleshooting in README.md."; exit 1; }
	@command -v npm >/dev/null || { echo "This needs Node.js 20.19 or newer. Get it from https://nodejs.org/ and open a new terminal."; exit 1; }
	python3 -m venv .venv
	.venv/bin/pip install -q -r backend/requirements.txt
	cd frontend && npm ci && npm run build

ready:
	@test -x .venv/bin/python && test -f frontend/dist/index.html || { echo "Setup has not finished. Run: make setup"; exit 1; }

refresh: ready    ## download the latest data (about two minutes)
	cd backend && $(PY) -m app.refresh

run: ready        ## open http://127.0.0.1:8000
	@cd backend && $(PY) -m app.main

verify: ready     ## download today's values again and recompute every score with separate code
	cd backend && $(PY) -m app.verify

test:
	.venv/bin/pytest -q

check: test       ## tests plus type-check
	cd frontend && npm run check

browser-test: ready  ## open every page in a real browser, on synthetic data
	cd frontend && npm run browser-test
