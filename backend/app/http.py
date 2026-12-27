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

    def get_bytes(self, url: str, hours: float | None = None, until: bytes | None = None) -> bytes:
        """`hours` says how long a stored copy is good for, if not the usual time: infinite for a document that never changes.
        `until` ends the download once these bytes have arrived, for a large file of which only the start is needed."""
        key = url if until is None else f"{url} until {until.decode()}"
        return self._cached(url, lambda r: r.content, key, hours, until)

    def live(self, url: str, retries: int | None = None) -> str:
        """Fetch without reading or writing the cache, for sources that forbid storage."""
        return self._fetch(url, retries).text

    def _cached(self, url: str, body, key: str | None = None, hours: float | None = None, until: bytes | None = None) -> bytes:
        if self.cache_dir is None:
            return body(self._fetch(url, until=until))
        path = self.cache_dir / hashlib.sha256((key or url).encode()).hexdigest()
        if path.exists() and time.time() - path.stat().st_mtime < (self.ttl if hours is None else hours * 3600):
            return path.read_bytes()
        data = body(self._fetch(url, until=until))
        # Write aside, then swap in, so another refresh never reads half a file.
        part = path.with_name(f"{path.name}.{uuid4().hex}")
        part.write_bytes(data)
        os.replace(part, path)
        return data

    def forget(self, url: str) -> None:
        """Drop a cached body that turned out to be unusable, so the next run asks again."""
        (self.cache_dir / hashlib.sha256(url.encode()).hexdigest()).unlink(missing_ok=True)

    def _start(self, url: str, until: bytes) -> httpx.Response:
        """The first part of a file, as far as `until`."""
        body = b""
        with self.client.stream("GET", url) as r:
            for part in r.iter_bytes():
                body += part
                if until in body[-len(part) - len(until):]:
                    break
            return httpx.Response(r.status_code, headers={"retry-after": r.headers.get("retry-after", "")}, content=body)

    def _fetch(self, url: str, retries: int | None = None, until: bytes | None = None) -> httpx.Response:
        retries = self.retries if retries is None else retries
        host = urlsplit(url).netloc
        problem, status = "", None
        for attempt in range(retries + 1):
            wait = self._last.get(host, 0) + self.min_interval - time.monotonic()
            if wait > 0:
                self.sleep(wait)
            delay = 2.0 ** attempt
            try:
                r = self.client.get(url) if until is None else self._start(url, until)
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
            if attempt < retries:
                self.sleep(delay)
        suffix = f" after {retries + 1} attempts" if retries else ""
        raise FetchError(f"{host}: {problem}{suffix}", status)
