"""HTTP API and dashboard host:  python -m app.main  (from backend/)"""
from __future__ import annotations

import asyncio
import logging
import math
import os
from contextlib import asynccontextmanager
from typing import Annotated

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import refresh, service
from .config import ROOT, countries, model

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
    model(), countries()   # fail at start-up, not on the first request, if configuration is invalid
    hours = float(os.environ.get("REFRESH_INTERVAL_HOURS") or 0)
    task = asyncio.create_task(refresh_forever(max(hours, 1))) if hours > 0 else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="Emerging Markets Risk Monitor", lifespan=lifespan)


def get_service() -> service.Service:
    s = service.current()
    if s is None:
        raise HTTPException(503, "No data yet. Run the refresh command, then reload.")
    return s


def get_weights(weights: Annotated[str | None, Query(description="e.g. macro:20,sovereign:30")] = None):
    """Category weights in any scale. Omitted categories get zero."""
    if not weights:
        return None
    known = {c.id for c in model().categories}
    out = {}
    for part in weights.split(","):
        name, _, number = part.partition(":")
        try:
            value = float(number)
        except ValueError:
            raise HTTPException(422, f"'{part}' is not a category:number pair") from None
        if name not in known or name in out:
            raise HTTPException(422, f"Unknown or repeated category '{name}'")
        if not math.isfinite(value) or not 0 <= value <= 1000:
            raise HTTPException(422, "Weights must be between 0 and 1000")
        out[name] = value
    if sum(out.values()) <= 0:
        raise HTTPException(422, "At least one weight must be above zero")
    return out


def country_list(codes: Annotated[str, Query(alias="countries")]) -> list[str]:
    known = {c.iso3 for c in countries()}
    out = list(dict.fromkeys(codes.upper().split(",")))
    if not set(out) <= known:
        raise HTTPException(404, "Unknown country code")
    return out


Svc = Annotated[service.Service, Depends(get_service)]
Weights = Annotated[dict | None, Depends(get_weights)]
Codes = Annotated[list[str], Depends(country_list)]


@app.get("/api/health")
def health():
    return {"status": "ok", "has_data": service.current() is not None}


@app.get("/api/overview")
def overview(s: Svc, w: Weights):
    return s.overview(w)


@app.get("/api/countries/{iso3}")
def country(iso3: str, s: Svc, w: Weights):
    if iso3.upper() not in {c.iso3 for c in countries()}:
        raise HTTPException(404, "Unknown country code")
    return s.country(iso3.upper(), w)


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
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))
