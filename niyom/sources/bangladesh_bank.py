"""Bangladesh Bank circulars source."""

from __future__ import annotations

from niyom.config import BB_CIRCULAR_LISTING, BB_CIRCULAR_LISTING_BN
from niyom.crawl.listing import parse_listing_page
from niyom.sources.base import BaseSource, Source


class BangladeshBankSource(BaseSource):
    name = "bangladesh-bank"

    def listing_urls(self) -> list[str]:
        return [BB_CIRCULAR_LISTING, BB_CIRCULAR_LISTING_BN]

    def parse_listing(self, html: str, source_page: str):
        return parse_listing_page(html, source_page=source_page)


# Protocol conformance (structural).
_: Source = BangladeshBankSource()
