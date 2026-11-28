"""Bangladesh Bank circulars source."""

from __future__ import annotations

from niyom.config import BB_CIRCULAR_LISTING, BB_CIRCULAR_LISTING_BN
from niyom.crawl.listing import parse_listing_page
from niyom.sources.base import Source, hash_id


class BangladeshBankSource:
    name = "bangladesh-bank"

    def listing_urls(self) -> list[str]:
        return [BB_CIRCULAR_LISTING, BB_CIRCULAR_LISTING_BN]

    def parse_listing(self, html: str, source_page: str):
        return parse_listing_page(html, source_page=source_page)

    def make_id(self, ref_no: str, url: str) -> str:
        return hash_id(ref_no, url)


# Protocol conformance (structural).
_: Source = BangladeshBankSource()
