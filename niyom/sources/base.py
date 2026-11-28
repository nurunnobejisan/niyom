"""Source plugin protocol for circular intake.

A `Source` describes one site that publishes circulars. Implementations live in
this package (see `bangladesh_bank.py`, `bfiu.py`). The intake pipeline
(`niyom.sources.intake`) is source-agnostic: it only depends on this protocol.
"""

from __future__ import annotations

import hashlib
from typing import Callable, Protocol

from niyom.models import ListingRow


class Source(Protocol):
    name: str

    def listing_urls(self) -> list[str]:
        """URLs of listing pages to crawl (first page is enough; pagination handled)."""
        ...

    def parse_listing(self, html: str, source_page: str) -> list[ListingRow]:
        """Parse one listing page into rows."""
        ...

    def make_id(self, ref_no: str, url: str) -> str:
        """Idempotent circular id = hash of official ref no + URL."""
        ...


def hash_id(ref_no: str, url: str, prefix: str = "c") -> str:
    """ID = sha256(ref_no + '|' + url), truncated. Spec: idempotent detection."""
    seed = f"{(ref_no or '').strip()}|{(url or '').strip()}"
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def default_parse_listing(html: str, source_page: str) -> list[ListingRow]:
    from niyom.crawl.listing import parse_listing_page

    return parse_listing_page(html, source_page=source_page)
