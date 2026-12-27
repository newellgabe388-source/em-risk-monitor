"""HTTP API and dashboard host:  python -m app.main  (from backend/)"""
from __future__ import annotations

import asyncio
import csv
import io
import logging
import math
import os
import re
import socket
import sys
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import assistant, headlines, refresh, service, store
from .config import ROOT, calpers, classifications, countries, equity, model, news, problem, scenarios
from .http import Http
from .providers import LIVE, NEWS

log = logging.getLogger("uvicorn.error")
DIST = ROOT / "frontend" / "dist"


def public_hostname(value: str) -> str:
    host = value.strip().lower()
    if host and (len(host) > 253 or "." not in host or
                 any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in host.split("."))):
        raise ValueError("PUBLIC_HOST must be a single hostname without a scheme, wildcard, port or path")
    return host


PUBLIC_HOST = public_hostname(os.getenv("PUBLIC_HOST", ""))
INTERVAL = float(os.getenv("REFRESH_INTERVAL_HOURS", "6") or 0)
if not math.isfinite(INTERVAL) or INTERVAL < 0:
    raise ValueError("REFRESH_INTERVAL_HOURS must be zero or a positive number")
INTERVAL = max(1, INTERVAL) if INTERVAL else 0
schedule = {"refreshing": False, "next_refresh": None, "refresh_failed": False, "last_attempt": None}


async def wait_until(due: datetime):
    """Recheck the wall clock after sleep. The event loop's own clock can pause while a laptop is asleep."""
    while (remaining := (due - datetime.now(timezone.utc)).total_seconds()) > 0:
        await asyncio.sleep(min(60, remaining))


async def refresh_forever(hours: float):
    # Restarting a server with recent scores should not hammer the providers. The age of the file says nothing
    # about the scores, because headlines are saved to it all day.
    interval = timedelta(hours=hours)
    first_retry = timedelta(minutes=15)
    retry = first_retry
    due = datetime.now(timezone.utc)
    try:
        if last := await asyncio.to_thread(store.last_download, NEWS.NAME):
            schedule["last_attempt"] = last.isoformat()
            due = min(due, last) + interval
    except store.DataFileError:
        pass   # the download below reports what is wrong with the file
    while True:
        schedule["next_refresh"] = due.isoformat()
        await wait_until(due)
        schedule.update(refreshing=True, next_refresh=None)
        try:
            results = await asyncio.to_thread(refresh.run, force=True, with_headlines=False)
            schedule["refresh_failed"] = not refresh.has_scored_data(results)
            log.info("Scheduled refresh finished")
        except Exception:
            schedule["refresh_failed"] = True
            log.exception("Scheduled refresh failed; keeping existing data")
        finally:
            schedule["refreshing"] = False
        completed = datetime.now(timezone.utc)
        schedule["last_attempt"] = completed.isoformat()
        # The network may still be coming up after wake. Back off if the outage lasts.
        if schedule["refresh_failed"]:
            due = completed + retry
            retry = min(retry * 2, interval)
        else:
            due = completed + interval
            retry = first_retry


async def headlines_forever(minutes: float):
    """Headlines have a timer of their own: they arrive all day, and GDELT's search allows few requests at a time."""
    while True:
        try:
            if store.db_path().exists():   # the scores come first
                await asyncio.to_thread(headlines.collect)
        except Exception:
            log.exception("Headline round failed; the next one tries again")
        await wait_until(datetime.now(timezone.utc) + timedelta(minutes=minutes))


@asynccontextmanager
async def lifespan(_: FastAPI):
    if wrong := problem():      # at start-up, not on the first request
        raise ValueError(wrong)
    tasks = [asyncio.create_task(refresh_forever(INTERVAL)),
             asyncio.create_task(headlines_forever(news()["check_minutes"]))] if INTERVAL else []
    yield
    for task in tasks:
        task.cancel()


# No /docs page: it loads code from another site, which the policy below forbids.
app = FastAPI(title="Emerging Markets Risk Monitor", lifespan=lifespan, docs_url=None, redoc_url=None)
# Another website can point its own name at this computer. Refusing unknown names stops it from using the app.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"] + ([PUBLIC_HOST] if PUBLIC_HOST else []))


@app.middleware("http")
async def protect(request: Request, call_next):
    """Only this app's own code may run on its pages, and no other site may put them in a frame."""
    r = await call_next(request)
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    return r


def get_service() -> service.Service:
    try:
        s = service.current()
    except store.DataFileError as e:
        raise HTTPException(503, "Data temporarily unavailable." if PUBLIC_HOST else str(e)) from None
    if s is None:
        if schedule["refreshing"] or PUBLIC_HOST:
            raise HTTPException(503, "Waiting for the first data download. This page will update automatically.")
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


def get_weights(weights: Annotated[str | None, Query(max_length=500, description="e.g. macro:20,sovereign:30")] = None):
    """Category weights in any scale. Omitted categories get zero."""
    if not weights:
        return None
    return positive(pairs(weights, {c.id: (0, 1000) for c in model().categories}))


def get_scheme(classification: Annotated[str | None, Query(max_length=20, description="ftse or msci")] = None):
    """Whose list of emerging markets to average and rank. Omitted: the default in classifications.yaml."""
    if classification and classification not in classifications():
        raise HTTPException(422, "Unknown classification")
    return classification or None


def get_holdings(holdings: str) -> dict[str, float]:
    out = positive(pairs(holdings, {c.iso3: (0, 100) for c in countries()}))
    if sum(out.values()) > 100 + 1e-6:
        raise HTTPException(422, "Country weights add up to more than 100%")
    return out


def get_changes(changes: str):
    """Parse "scenario.parameter:number", e.g. usd.shock:15."""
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
Scheme = Annotated[str | None, Depends(get_scheme)]
Code = Annotated[str, Depends(one_country)]
Codes = Annotated[list[str], Depends(country_list)]


@app.get("/api/health")
def health():
    version = service.revision()
    state = headlines.State.load()
    # A new headline should refresh stored analysis without spending the owner's live data allowance.
    live_revision = f"{date.today()}:{schedule.get('last_attempt') or ''}"
    return {"status": "ok", "has_data": version is not None, "revision": version, "interval_hours": INTERVAL, **schedule,
            "live_revision": live_revision,
            "headlines_checked": f"{state.checked}Z" if state.checked else None}


def for_display(data: dict):
    if PUBLIC_HOST:
        for source in data["sources"]:
            source["errors"] = None   # local paths and upstream error messages stay private
    return data


@app.get("/api/overview")
def overview(s: Svc, w: Weights, scheme: Scheme):
    return for_display(s.overview(w, scheme))


@app.get("/api/countries/{iso3}")
def country(iso3: Code, s: Svc, w: Weights, scheme: Scheme):
    return s.country(iso3, w, scheme)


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
def briefing(iso3: Code, s: Svc, w: Weights, scheme: Scheme):
    """The sourced facts, plus the AI briefing if one is already stored. Never contacts the AI provider."""
    f = s.facts(iso3, w, scheme)
    if PUBLIC_HOST:
        return f | {"ai": {"available": False, "model": ""}, "briefing": None}
    return f | {"ai": {"available": assistant.make_client() is not None, "model": assistant.model_name()},
                "briefing": assistant.saved(f["name"], f["facts"])}


@app.post("/api/countries/{iso3}/briefing")
def write_briefing(iso3: Code, s: Svc, w: Weights, scheme: Scheme, x_requested_by: Annotated[str | None, Header()] = None):
    """Ask the AI provider for a briefing. This can cost money, so other websites must not be able to trigger it:
    a browser will not send this custom header across sites."""
    if PUBLIC_HOST or x_requested_by != "em-risk-monitor":
        raise HTTPException(403, "Start briefings from the dashboard")
    f = s.facts(iso3, w, scheme)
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
    key = None if PUBLIC_HOST else LIVE.key()
    if key is None or s.is_demo():
        return {"state": "demo" if key else "off", "errors": [], "series": []}
    return service.global_conditions(*LIVE.fetch(Http(**LIVE.CLIENT), key), date.today())


@app.get("/api/equity")
def equity_markets(s: Svc, scheme: Scheme):
    """Share markets from monthly fund returns, which are public and stored."""
    return s.equity(scheme)


@app.get("/api/equity/daily")
def daily_equity_markets(s: Svc, scheme: Scheme, response: Response, x_requested_by: Annotated[str | None, Header()] = None,
                         brief: bool = False):
    """The same from Nasdaq's daily indexes, live from FRED with the owner's key. For personal use, so never on a public host, never stored."""
    response.headers["Cache-Control"] = "no-store"
    if x_requested_by != "em-risk-monitor":
        raise HTTPException(403, "Only the dashboard can ask for this")
    key = None if PUBLIC_HOST else LIVE.key()
    if key is None or s.is_demo():
        return {"state": "demo" if key else "off", "errors": []}
    settings = equity()["daily"]
    names = {settings["benchmark"]["id"]: settings["benchmark"]["name"]} | {settings["markets"][c.iso3]: c.name for c in countries()
                                                                          if c.iso3 in settings["markets"]}
    # The Overview needs only the latest interval. Allow for holidays without requesting years of prices.
    start = (date.today() - timedelta(days=31 if brief else 5 * 366 + 45)).isoformat()
    page = s.daily_equity(*LIVE.fetch_indexes(Http(**LIVE.CLIENT), key, names, start), scheme)
    if not brief or page["state"] != "ok":
        return page
    return {k: page[k] for k in ("state", "errors", "end", "share_mover")} | {
        "markets": [{"iso3": r["iso3"], "performance": {"day": r["performance"]["day"]}} for r in page["markets"]]}


@app.get("/api/compare")
def compare(codes: Codes, s: Svc, w: Weights, scheme: Scheme):
    if not 2 <= len(codes) <= 4:
        raise HTTPException(422, "Choose two to four countries")
    return s.compare(codes, w, scheme)


@app.get("/api/series/{indicator}")
def series(indicator: str, codes: Codes, s: Svc):
    if indicator not in {i.id for i in model().indicators}:
        raise HTTPException(404, "Unknown indicator")
    return s.series(indicator, codes)


class Fund(BaseModel):
    """What to analyse. Only the visitor's own mix needs holdings, and CalPERS' disclosed shares have a size of their own."""
    model_config = ConfigDict(allow_inf_nan=False)
    mode: Literal["calpers", "benchmark", "own"] = "own"
    holdings: str = Field("", max_length=2000, description="e.g. BRA:10,IND:15, % of the whole fund")
    fund_bn: float | None = Field(None, gt=0, le=100000)


class StressTest(Fund):
    changes: str = Field("", max_length=2000, description="e.g. usd.shock:15")


# As the body of a request, nothing else may be in it. In an address the weights and the classification stand beside it.
class FundRequest(Fund, extra="forbid"):
    pass


class StressTestRequest(StressTest, extra="forbid"):
    pass


def get_mix(s: service.Service, r: Fund):
    try:
        return s.mix(r.mode, get_holdings(r.holdings) if r.mode == "own" else None, r.fund_bn)
    except service.NotStored as e:
        raise HTTPException(503, str(e)) from None


@app.get("/api/portfolio")
def portfolio(r: Annotated[Fund, Query()], s: Svc, w: Weights, scheme: Scheme):
    return s.portfolio(get_mix(s, r), w, scheme)


@app.get("/api/scenarios")
def scenario_results(r: Annotated[StressTest, Query()], s: Svc):
    return s.scenarios(get_mix(s, r), get_changes(r.changes))


# Browser requests keep hypothetical weights and fund size out of URLs and proxy access logs.
@app.post("/api/portfolio")
def analyse_portfolio(r: FundRequest, s: Svc, w: Weights, scheme: Scheme):
    return s.portfolio(get_mix(s, r), w, scheme)


@app.post("/api/scenarios")
def analyse_scenarios(r: StressTestRequest, s: Svc):
    return s.scenarios(get_mix(s, r), get_changes(r.changes))


@app.get("/api/calpers")
def calpers_shares(s: Svc, w: Weights, scheme: Scheme):
    """What CalPERS published about its emerging market shares."""
    return s.disclosed(w, scheme)


@app.get("/api/calpers/holdings.csv")
def calpers_holdings():
    """The list of securities with the country and industry that this project gave each line."""
    name = f"holdings-{calpers()['list']['as_of']}.csv"
    return FileResponse(ROOT / "calpers" / name, media_type="text/csv; charset=utf-8", filename=f"calpers-{name}")


@app.get("/api/methodology")
def methodology(s: Svc, w: Weights, scheme: Scheme):
    return for_display(s.methodology(w, scheme))


@app.get("/api/{path:path}", include_in_schema=False)
def unknown_api(path: str):
    raise HTTPException(404, "No such endpoint")


if (DIST / "assets").exists():   # built dashboard present; the API works without it
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/dashboard.png", include_in_schema=False)
    def preview_image():
        return FileResponse(ROOT / "docs" / "dashboard.png", media_type="image/png")

    @app.get("/{path:path}", include_in_schema=False)
    def dashboard(path: str):
        """Every other path is a page of the single-page app."""
        if PUBLIC_HOST:
            # Social crawlers need an absolute URL. Never derive metadata from request headers.
            html = (DIST / "index.html").read_text(encoding="utf-8")
            image = f'<meta property="og:image" content="https://{PUBLIC_HOST}/dashboard.png" />'
            return HTMLResponse(html.replace("</head>", image + "</head>"), headers={"Cache-Control": "no-cache"})
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    if wrong := problem():
        sys.exit(wrong)
    port = int(os.environ.get("PORT") or 8000)
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            sys.exit(f"Port {port} is already in use. If the app is already running, open http://127.0.0.1:{port}\n"
                     f"To use another port:  PORT={port + 1} make run")
    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)
