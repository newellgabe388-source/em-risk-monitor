.PHONY: setup ready refresh headlines run verify calpers test check browser-test start-at-login stop-at-login
PY = ../.venv/bin/python

setup:            ## install everything and build the dashboard
	@python3 -c "import sys; sys.exit(sys.version_info < (3, 12))" || { echo "This needs Python 3.12 or newer. Get it from https://www.python.org/downloads/ and see Troubleshooting in README.md."; exit 1; }
	@command -v npm >/dev/null || { echo "This needs Node.js 20.19 or newer. Get it from https://nodejs.org/ and open a new terminal."; exit 1; }
	python3 -m venv .venv
	.venv/bin/pip install -q -r backend/requirements.txt
	cd frontend && npm ci && npm run build

ready:
	@test -x .venv/bin/python && test -f frontend/dist/index.html || { echo "Setup has not finished. Run: make setup"; exit 1; }

refresh: ready    ## download the latest data, bypassing the local HTTP cache
	cd backend && $(PY) -m app.refresh --force

headlines: ready  ## collect new headlines now and count them by market
	cd backend && $(PY) -m app.headlines

run: ready        ## open http://127.0.0.1:8000
	@cd backend && $(PY) -m app.main

start-at-login: ready   ## macOS: run locally now and at login
	@.venv/bin/python scripts/login.py install

stop-at-login:          ## macOS: stop and remove the login service
	@python3 scripts/login.py remove

verify: ready     ## download today's values again and recompute scores and share market measures with separate code
	cd backend && $(PY) -m app.verify

calpers: ready    ## read CalPERS' published list of securities again (about 150 MB, some minutes the first time)
	.venv/bin/pip install -q -r backend/requirements-import.txt
	cd backend && $(PY) -m app.calpers_import

test:
	PUBLIC_HOST= REFRESH_INTERVAL_HOURS= .venv/bin/pytest -q

check: test       ## tests plus type-check
	cd frontend && npm run check

browser-test: ready  ## open every page in a real browser, on synthetic data
	cd frontend && npm run browser-test
