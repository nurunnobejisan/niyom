"""HTTP client with politeness controls: robots.txt, rate limiting, caching.

Hard rules (DATA_STATEMENT.md):
  * honour robots.txt — refuse to fetch if disallowed
  * at most 1 request every MIN_REQUEST_INTERVAL_S seconds
  * descriptive User-Agent with a contact email
  * cache every response on disk so nothing is fetched twice
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from niyom.config import (
    CACHE_DIR,
    MAX_RETRIES,
    MIN_REQUEST_INTERVAL_S,
    REQUEST_TIMEOUT_S,
    USER_AGENT,
)


class RobotsBlocked(RuntimeError):
    """Raised when robots.txt disallows the requested path."""


class FetchError(RuntimeError):
    """Raised after all retries failed."""


@dataclass
class RateLimiter:
    """Enforces a minimum interval between requests (shared across a host)."""

    min_interval: float = MIN_REQUEST_INTERVAL_S
    _last: dict[str, float] = field(default_factory=dict)

    def wait(self, host: str) -> None:
        now = time.monotonic()
        prev = self._last.get(host, 0.0)
        delta = now - prev
        if delta < self.min_interval:
            time.sleep(self.min_interval - delta)
        self._last[host] = time.monotonic()


class _RobotsCache:
    def __init__(self) -> None:
        self._parsers: dict[str, RobotFileParser | None] = {}

    def allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._parsers:
            rp = RobotFileParser()
            rp.set_url(f"{origin}/robots.txt")
            try:
                resp = httpx.get(
                    f"{origin}/robots.txt",
                    headers={"User-Agent": USER_AGENT},
                    timeout=REQUEST_TIMEOUT_S,
                    follow_redirects=True,
                )
                if resp.status_code >= 400:
                    rp.parse([])  # no robots.txt -> everything allowed
                else:
                    rp.parse(resp.text.splitlines())
            except httpx.HTTPError:
                rp.parse([])  # network failure on robots.txt: fail open but log-less
            self._parsers[origin] = rp
        cached = self._parsers[origin]
        if cached is None:
            return True
        return cached.can_fetch(USER_AGENT, url)


class Fetcher:
    """Rate-limited, robots-aware, disk-caching HTTP client.

    `cache_dir=None` disables the on-disk cache (used by tests with a mock
    transport). Every successful body is written under cache_dir keyed by a
    hash of the URL, so repeated runs never refetch.
    """

    def __init__(
        self,
        cache_dir: Path | str | None = CACHE_DIR,
        respect_robots: bool = True,
        rate_limiter: RateLimiter | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: bool = True,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.respect_robots = respect_robots
        self.rate_limiter = rate_limiter or RateLimiter(
            min_interval=MIN_REQUEST_INTERVAL_S if sleep else 0.0
        )
        self._robots = _RobotsCache()
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT_S,
            follow_redirects=True,
            transport=transport,
        )
        self.request_count = 0  # live-validation guard: keep it small

    # -- cache ---------------------------------------------------------------
    def _cache_path(self, url: str) -> Path | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
        return self.cache_dir / f"{digest}.body"

    def cache_lookup(self, url: str) -> bytes | None:
        p = self._cache_path(url)
        if p and p.exists():
            return p.read_bytes()
        return None

    def cache_put(self, url: str, body: bytes) -> None:
        p = self._cache_path(url)
        if p:
            p.write_bytes(body)
            meta = p.with_suffix(".meta.json")
            meta.write_text(json.dumps({"url": url}, ensure_ascii=False))

    # -- fetch ---------------------------------------------------------------
    def fetch(self, url: str, use_cache: bool = True) -> bytes:
        if use_cache:
            cached = self.cache_lookup(url)
            if cached is not None:
                return cached
        if self.respect_robots and not self._robots.allowed(url):
            raise RobotsBlocked(f"robots.txt disallows fetching {url}")
        self.rate_limiter.wait(urlparse(url).netloc)
        last_exc: Exception | None = None
        for attempt in range(MAX_RETRIES):
            try:
                self.request_count += 1
                resp = self._client.get(url)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(
                        f"retryable status {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                resp.raise_for_status()
                body = resp.content
                self.cache_put(url, body)
                return body
            except (httpx.HTTPError, httpx.StreamError) as exc:
                last_exc = exc
                if attempt < MAX_RETRIES - 1:
                    time.sleep(2**attempt)
        raise FetchError(f"failed to fetch {url}: {last_exc}")

    def fetch_text(self, url: str, use_cache: bool = True) -> str:
        return self.fetch(url, use_cache=use_cache).decode("utf-8", errors="replace")

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> Fetcher:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
