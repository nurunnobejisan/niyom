"""Crawler orchestration: listing pages → PDF fetch → ingestion state.

Incremental: a state file records which listing pages were visited and which
circular IDs already exist, so a re-run only fetches new items. Resumable: any
interruption leaves the state file consistent (written after each page).
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from niyom.config import BB_CIRCULAR_LISTING, BB_CIRCULAR_LISTING_BN, DATA_DIR
from niyom.crawl.client import Fetcher, RobotsBlocked
from niyom.crawl.listing import extract_next_pages, parse_listing_page
from niyom.models import ListingRow

STATE_FILE = DATA_DIR / "crawl_state.json"


@dataclass
class CrawlState:
    visited_pages: list[str] = field(default_factory=list)
    seen_hashes: list[str] = field(default_factory=list)  # pdf content hashes
    last_run: str = ""

    @classmethod
    def load(cls, path: Path = STATE_FILE) -> CrawlState:
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
            except (json.JSONDecodeError, TypeError):
                return cls()
        return cls()

    def save(self, path: Path = STATE_FILE) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.__dict__, ensure_ascii=False, indent=2), encoding="utf-8"
        )


@dataclass
class CrawlResult:
    rows: list[ListingRow] = field(default_factory=list)
    new_rows: list[ListingRow] = field(default_factory=list)
    pages_visited: int = 0
    skipped_robots: bool = False
    errors: list[str] = field(default_factory=list)


def crawl_listings(
    fetcher: Fetcher,
    pages: list[str] | None = None,
    state: CrawlState | None = None,
    max_pages: int = 20,
    follow_pagination: bool = True,
    on_page=None,
    parse_listing=None,
) -> CrawlResult:
    """Walk circular listing pages (English + Bangla by default).

    `on_page(rows, page_url)` is called for each page; the crawler itself does
    not persist rows — ingestion lives one layer up (see pipeline.py).
    """
    state = state or CrawlState.load()
    pages = pages or [BB_CIRCULAR_LISTING, BB_CIRCULAR_LISTING_BN]
    result = CrawlResult()
    queue = list(pages)
    visited: set[str] = set()

    while queue and result.pages_visited < max_pages:
        url = queue.pop(0)
        if url in visited:
            continue
        visited.add(url)
        try:
            html = fetcher.fetch_text(url, use_cache=True)
        except RobotsBlocked:
            result.skipped_robots = True
            result.errors.append(f"blocked by robots.txt: {url}")
            break
        except Exception as exc:  # network/parse errors must not kill a resume
            result.errors.append(f"{url}: {exc}")
            continue
        parser = parse_listing if parse_listing is not None else parse_listing_page
        rows = parser(html, source_page=url)
        result.rows.extend(rows)
        result.pages_visited += 1
        if url not in state.visited_pages:
            state.visited_pages.append(url)
        if on_page:
            on_page(rows, url)
        if follow_pagination:
            for nxt in extract_next_pages(html, url):
                if nxt not in visited and nxt not in queue:
                    queue.append(nxt)
        state.save()  # resumable: persist after every page

    known = set(state.seen_hashes)
    for row in result.rows:
        key = row.url_pdf or row.title
        if key and key not in known:
            known.add(key)
            result.new_rows.append(row)
    state.seen_hashes = sorted(known)
    state.last_run = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    state.save()
    return result


def fetch_pdf(fetcher: Fetcher, url: str) -> bytes:
    """Fetch (or read from cache) one circular PDF. Cached forever."""
    return fetcher.fetch(url, use_cache=True)
