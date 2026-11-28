"""Source-agnostic intake: crawl → extract → normalize → (optional) persist.

Uses a Source plugin for listing parsing and idempotent ids. Text is
normalized with banglish-normalizer when available.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from niyom.crawl.client import Fetcher
from niyom.crawl.crawler import crawl_listings, fetch_pdf
from niyom.extract.text import extract_document
from niyom.metadata.parser import parse_listing_row
from niyom.models import Circular, ListingRow
from niyom.pipeline import ingest_listing_rows
from niyom.sources.base import Source

try:  # optional dependency
    from banglish_normalizer import normalize as _bn_normalize
except Exception:  # pragma: no cover
    _bn_normalize = None


def _normalize_text(text: str) -> str:
    if not text:
        return text
    if _bn_normalize is not None:
        try:
            return _bn_normalize(text, digits_to="bn")
        except Exception:
            return text
    return text


def intake_source(
    source: Source,
    fetcher: Fetcher | None = None,
    max_pages: int = 5,
    max_pdfs: int = 0,
    follow_pagination: bool = False,
    run_ocr: bool = False,
    db=None,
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

    # Use existing ingestion for text extraction + upsert.
    report = None
    if db is not None:
        ingest_listing_rows(db, rows, fetcher=fetcher, max_pdfs=max_pdfs, run_ocr=run_ocr)
        circulars = list(db.all_circulars())
    else:
        # No db: build circulars in memory without text extraction.
        circulars = []
        for row in rows:
            c = parse_listing_row(row, text="")
            circulars.append(c)

    # Apply source idempotent ids + normalization.
    out: list[Circular] = []
    for c in circulars:
        # recompute id from ref no + url per spec
        ref_no = c.number or c.title
        url = c.pdf_url or c.source_url or ""
        c.id = source.make_id(ref_no, url)
        c.text = _normalize_text(c.text)
        out.append(c)
    return out
