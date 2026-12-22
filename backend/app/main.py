"""HTTP API and dashboard host:  python -m app.main  (from backend/)"""
from __future__ import annotations

import asyncio
import csv
import io
import logging
import math
import os
import socket
import sys
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import assistant, refresh, service, store
from .config import ROOT, countries, model, news, scenarios
from .http import Http
from .providers import LIVE

log = logging.getLogger("uvicorn.error")
DIST = ROOT / "frontend" / "dist"


async def refresh_forever(hours: float):
    while True:
        try:
            await asyncio.to_thread(refresh.run)
            log.info("Scheduled refresh finished")
        except Exception:
            log.exception("Scheduled refresh failed; keeping existing data")
        await asyncio.sleep(hours * 3600)


@asynccontextmanager
async def lifespan(_: FastAPI):
    model(), countries(), scenarios(), news()   # fail at start-up, not on the first request, if configuration is invalid
    hours = float(os.environ.get("REFRESH_INTERVAL_HOURS") or 0)
    task = asyncio.create_task(refresh_forever(max(hours, 1))) if hours > 0 else None
    yield
    if task:
        task.cancel()


# No /docs page: it loads code from another site, which the policy below forbids.
app = FastAPI(title="Emerging Markets Risk Monitor", lifespan=lifespan, docs_url=None, redoc_url=None)
# Another website can point its own name at this computer. Refusing unknown names stops it from using the app.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def protect(request: Request, call_next):
    """Only this app's own code may run on its pages, and no other site may put them in a frame."""
    r = await call_next(request)
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    return r


def get_service() -> service.Service:
    try:
        s = service.current()
    except store.DataFileError as e:
        raise HTTPException(503, str(e)) from None
    if s is None:
        raise HTTPException(503, "No data yet. Run the refresh command, then reload.")
    return s


def pairs(text: str, limits: dict[str, tuple]) -> dict[str, float]:
    """Parse "name:number,name:number", accepting only known names within their limits."""
    out = {}
    for part in text.split(","):
        name, _, number = part.partition(":")
        if name not in limits or name in out:
            raise HTTPException(422, f"Unknown or repeated name '{name}'")
        try:
            value = float(number)
        except ValueError:
            raise HTTPException(422, f"'{part}' is not a name:number pair") from None
        low, high = limits[name]
        if not math.isfinite(value) or not low <= value <= high:
            raise HTTPException(422, f"'{name}' must be between {low} and {high}")
        out[name] = value
    return out


def positive(values: dict[str, float]) -> dict[str, float]:
    if sum(values.values()) <= 0:
        raise HTTPException(422, "At least one weight must be above zero")
    return values


def get_weights(weights: Annotated[str | None, Query(description="e.g. macro:20,sovereign:30")] = None):
    """Category weights in any scale. Omitted categories get zero."""
    if not weights:
        return None
    return positive(pairs(weights, {c.id: (0, 1000) for c in model().categories}))


def get_holdings(holdings: Annotated[str, Query(max_length=2000, description="e.g. BRA:10,IND:15, % of portfolio")]):
    out = positive(pairs(holdings, {c.iso3: (0, 100) for c in countries()}))
    if sum(out.values()) > 100 + 1e-6:
        raise HTTPException(422, "Country weights add up to more than 100%")
    return out


def get_changes(changes: Annotated[str | None, Query(max_length=2000, description="e.g. usd.shock:15")] = None):
    if not changes:
        return None
    limits = {f"{s['id']}.{k}": p["values"][1:] for s in scenarios() for k, p in s["params"].items()}
    out: dict[str, dict[str, float]] = {}
    for name, value in pairs(changes, limits).items():
        scenario, param = name.split(".")
        out.setdefault(scenario, {})[param] = value
    return out


def one_country(iso3: str) -> str:
    if iso3.upper() not in {c.iso3 for c in countries()}:
        raise HTTPException(404, "Unknown country code")
    return iso3.upper()


def country_list(codes: Annotated[str, Query(alias="countries")]) -> list[str]:
    known = {c.iso3 for c in countries()}
    out = list(dict.fromkeys(codes.upper().split(",")))
    if not set(out) <= known:
        raise HTTPException(404, "Unknown country code")
    return out


Svc = Annotated[service.Service, Depends(get_service)]
Weights = Annotated[dict | None, Depends(get_weights)]
Code = Annotated[str, Depends(one_country)]
Codes = Annotated[list[str], Depends(country_list)]
Holdings = Annotated[dict, Depends(get_holdings)]
Changes = Annotated[dict | None, Depends(get_changes)]


@app.get("/api/health")
def health():
    return {"status": "ok", "has_data": store.db_path().exists()}


@app.get("/api/overview")
def overview(s: Svc, w: Weights):
    return s.overview(w)


@app.get("/api/countries/{iso3}")
def country(iso3: Code, s: Svc, w: Weights):
    return s.country(iso3, w)


@app.get("/api/countries/{iso3}/data.csv")
def country_csv(iso3: Code, s: Svc, w: Weights):
    """Every indicator behind the score, with its provenance."""
    detail = s.country(iso3, w)
    columns = ["id", "name", "value", "unit", "obs_date", "status", "score", "effective_weight", "contribution",
               "contribution_year_ago", "source", "source_series", "source_url", "published_at", "retrieved_at"]
    text = io.StringIO()
    rows = csv.writer(text)
    rows.writerow(["scored_as_of", "country", "category", *columns])
    for c in detail["categories"]:
        for i in c["indicators"]:
            rows.writerow([detail["as_of"], iso3, c["name"], *(i[k] for k in columns)])
    return Response(text.getvalue(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{iso3}-{detail["as_of"]}.csv"'})


@app.get("/api/countries/{iso3}/briefing")
def briefing(iso3: Code, s: Svc, w: Weights):
    """The sourced facts, plus the AI briefing if one is already stored. Never contacts the AI provider."""
    f = s.facts(iso3, w)
    return f | {"ai": {"available": assistant.make_client() is not None, "model": assistant.model_name()},
                "briefing": assistant.saved(f["name"], f["facts"])}


@app.post("/api/countries/{iso3}/briefing")
def write_briefing(iso3: Code, s: Svc, w: Weights, x_requested_by: Annotated[str | None, Header()] = None):
    """Ask the AI provider for a briefing. This can cost money, so other websites must not be able to trigger it:
    a browser will not send this custom header across sites."""
    if x_requested_by != "em-risk-monitor":
        raise HTTPException(403, "Start briefings from the dashboard")
    f = s.facts(iso3, w)
    if f["demo"]:
        raise HTTPException(409, "Briefings are switched off for demonstration data")
    try:
        return assistant.write(f["name"], f["facts"])
    except assistant.AssistantError as e:
        raise HTTPException(503, str(e)) from None


@app.get("/api/global")
def global_conditions(s: Svc, response: Response, x_requested_by: Annotated[str | None, Header()] = None):
    """Live FRED data. Fetched on every call and never stored, because FRED's terms forbid storing it."""
    response.headers["Cache-Control"] = "no-store"
    if x_requested_by != "em-risk-monitor":   # other websites must not be able to use up the FRED allowance
        raise HTTPException(403, "Only the dashboard can ask for this")
    key = LIVE.key()
    if key is None or s.is_demo():
        return {"state": "demo" if key else "off", "errors": [], "series": []}
    return service.global_conditions(*LIVE.fetch(Http(**LIVE.CLIENT), key), date.today())


@app.get("/api/compare")
def compare(codes: Codes, s: Svc, w: Weights):
    if not 2 <= len(codes) <= 4:
        raise HTTPException(422, "Choose two to four countries")
    return s.compare(codes, w)


@app.get("/api/series/{indicator}")
def series(indicator: str, codes: Codes, s: Svc):
    if indicator not in {i.id for i in model().indicators}:
        raise HTTPException(404, "Unknown indicator")
    return s.series(indicator, codes)


@app.get("/api/portfolio")
def portfolio(h: Holdings, s: Svc, w: Weights):
    return s.portfolio(h, w)


@app.get("/api/scenarios")
def scenario_results(h: Holdings, changes: Changes, s: Svc):
    return s.scenarios(h, changes)


@app.get("/api/methodology")
def methodology(s: Svc, w: Weights):
    return s.methodology(w)


@app.get("/api/{path:path}", include_in_schema=False)
def unknown_api(path: str):
    raise HTTPException(404, "No such endpoint")


if (DIST / "assets").exists():   # built dashboard present; the API works without it
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def dashboard(path: str):
        """Every other path is a page of the single-page app."""
        return FileResponse(DIST / "index.html")


if __name__ == "__main__":
    port = int(os.environ.get("PORT") or 8000)
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            sys.exit(f"Port {port} is already in use. If the app is already running, open http://127.0.0.1:{port}\n"
                     f"To use another port:  PORT={port + 1} make run")
    uvicorn.run(app, host="127.0.0.1", port=port)   # this computer only: the app has no login
