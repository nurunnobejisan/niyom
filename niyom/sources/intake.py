"""Source-agnostic intake: crawl → extract → normalize → (optional) persist.

Uses a Source plugin for listing parsing and idempotent ids. Text is
normalized with the source's normalize_text (banglish-normalizer by default).
"""

from __future__ import annotations

from typing import Any

from niyom.crawl.client import Fetcher
from niyom.crawl.crawler import crawl_listings, fetch_pdf
from niyom.extract.text import extract_document
from niyom.metadata.parser import parse_listing_row
from niyom.models import Circular, ListingRow
from niyom.pipeline import ingest_listing_rows
from niyom.sources.base import Source


def intake_source(
    source: Source,
    fetcher: Fetcher | None = None,
    max_pages: int = 5,
    max_pdfs: int = 0,
    run_ocr: bool = False,
    db=None,
    skip_existing: bool = True,
    follow_pagination: bool = False,
) -> list[Circular]:
    """Run one intake pass for `source`. Returns the resulting Circulars."""
    if fetcher is None:
        return []

    crawl = crawl_listings(
        fetcher,
        pages=source.listing_urls(),
        parse_listing=source.parse_listing,
        max_pages=max_pages,
        follow_pagination=follow_pagination,
    )
    rows = crawl.rows
    if not rows:
        return []

    if db is not None:
        ingest_listing_rows(db, rows, fetcher=fetcher, max_pdfs=max_pdfs, run_ocr=run_ocr)
        circulars = list(db.all_circulars())
    else:
        circulars = []
        for row in rows:
            circulars.append(parse_listing_row(row, text=""))

    out: list[Circular] = []
    for c in circulars:
        if skip_existing and db is not None:
            # already-counted check is handled by upsert; nothing to skip here
            pass
        ref_no = c.number or c.title
        url = c.pdf_url or c.source_url or ""
        readable = c.id  # readable base produced by parse_listing_row
        c.id = source.make_id(ref_no, url, readable=readable)
        c.source = source.name
        c.text = source.normalize_text(c.text)
        out.append(c)
    return out
