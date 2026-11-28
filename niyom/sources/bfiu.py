"""BFIU circulars source.

BFIU circulars are published on the same Bangladesh Bank listing table (rows
whose department/title references BFIU). This source filters listing rows to
BFIU ones and tags them accordingly.
"""

from __future__ import annotations

from niyom.config import BB_CIRCULAR_LISTING
from niyom.crawl.listing import parse_listing_page
from niyom.models import ListingRow
from niyom.sources.base import Source, hash_id


def _is_bfiu(row: ListingRow) -> bool:
    blob = f"{row.title} {row.department}".upper()
    return "BFIU" in blob


class BFIUSource:
    name = "bfiu"

    def listing_urls(self) -> list[str]:
        return [BB_CIRCULAR_LISTING]

    def parse_listing(self, html: str, source_page: str):
        rows = parse_listing_page(html, source_page=source_page)
        return [r for r in rows if _is_bfiu(r)]

    def make_id(self, ref_no: str, url: str) -> str:
        return hash_id(ref_no, url)


_: Source = BFIUSource()
