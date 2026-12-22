"""HTTP client shared by all providers: cache, retries, back-off and request spacing."""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(Exception):
    """A request that failed for good. The message is safe to show to users: it never holds the address,
    which can contain a key. `status` is the HTTP status, or None if there was no answer."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class Http:
    def __init__(self, cache_dir: Path | None, ttl_hours: float = 12, min_interval: float = 0.4,
                 retries: int = 3, timeout: float = 60, transport: httpx.BaseTransport | None = None, sleep=time.sleep):
        self.cache_dir = cache_dir
        self.ttl = ttl_hours * 3600
        self.min_interval = min_interval
        self.retries = retries
        self.sleep = sleep
        self._last: dict[str, float] = {}
        self.client = httpx.Client(
            timeout=timeout, follow_redirects=True, transport=transport,
            headers={"User-Agent": "em-risk-monitor/0.1 (educational research tool)"},
        )
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    def get(self, url: str) -> str:
        return self._cached(url, lambda r: r.text.encode()).decode()

    def get_bytes(self, url: str) -> bytes:
        return self._cached(url, lambda r: r.content)

    def live(self, url: str) -> str:
        """Fetch without reading or writing the cache, for sources that forbid storage."""
        return self._fetch(url).text

    def _cached(self, url: str, body) -> bytes:
        path = self.cache_dir / hashlib.sha256(url.encode()).hexdigest()
        if path.exists() and time.time() - path.stat().st_mtime < self.ttl:
            return path.read_bytes()
        data = body(self._fetch(url))
        # Write aside, then swap in, so another refresh never reads half a file.
        part = path.with_name(f"{path.name}.{uuid4().hex}")
        part.write_bytes(data)
        os.replace(part, path)
        return data

    def forget(self, url: str) -> None:
        """Drop a cached body that turned out to be unusable, so the next run asks again."""
        (self.cache_dir / hashlib.sha256(url.encode()).hexdigest()).unlink(missing_ok=True)

    def _fetch(self, url: str) -> httpx.Response:
        host = urlsplit(url).netloc
        problem, status = "", None
        for attempt in range(self.retries + 1):
            wait = self._last.get(host, 0) + self.min_interval - time.monotonic()
            if wait > 0:
                self.sleep(wait)
            delay = 2.0 ** attempt
            try:
                r = self.client.get(url)
            except httpx.ProxyError as e:
                raise FetchError(f"{host}: blocked by a proxy ({e})") from e
            except httpx.TransportError as e:
                problem, status = type(e).__name__, None
            else:
                if r.status_code == 200:
                    return r
                problem, status = f"HTTP {r.status_code}", r.status_code
                if r.status_code not in RETRY_STATUS:
                    raise FetchError(f"{host}: {problem}", status)
                if r.headers.get("retry-after", "").isdigit():
                    delay = min(int(r.headers["retry-after"]), 60)
            finally:
                self._last[host] = time.monotonic()
            if attempt < self.retries:
                self.sleep(delay)
        raise FetchError(f"{host}: {problem} after {self.retries + 1} attempts", status)
