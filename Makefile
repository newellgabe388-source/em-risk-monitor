.PHONY: setup refresh run test check
PY = ../.venv/bin/python

setup:            ## install everything and build the dashboard
	python3 -m venv .venv
	.venv/bin/pip install -q -r backend/requirements.txt
	cd frontend && npm ci && npm run build

refresh:          ## download the latest data (about two minutes)
	cd backend && $(PY) -m app.refresh

run:              ## open http://127.0.0.1:8000
	cd backend && $(PY) -m app.main

test:
	.venv/bin/pytest -q

check: test       ## tests plus type-check
	cd frontend && npm run check
