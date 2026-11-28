"""Tests for source plugins and intake."""

from __future__ import annotations

import httpx
from pathlib import Path

from niyom.crawl.client import Fetcher
from niyom.sources import BangladeshBankSource, BFIUSource, BaseSource
from niyom.sources.intake import intake_source
from niyom.storage.db import Database


def test_source_protocol_conformance():
    for src in (BangladeshBankSource(), BFIUSource()):
        assert src.name
        assert callable(src.listing_urls)
        assert callable(src.parse_listing)
        assert callable(src.make_id)
        assert callable(src.normalize_text)


def test_bfiu_source_filters():
    html = Path("tests/fixtures/html/listing_en.html").read_text(encoding="utf-8")
    src = BFIUSource()
    rows = src.parse_listing(html, source_page="p1")
    assert all("BFIU" in (r.title + " " + r.department).upper() for r in rows)


def test_intake_produces_circulars():
    html = Path("tests/fixtures/html/listing_en.html").read_text(encoding="utf-8")
    pdf = Path("tests/fixtures/pdf/unicode_bangla.pdf").read_bytes()

    def handler(request):
        u = str(request.url)
        if u.endswith(".pdf"):
            return httpx.Response(200, content=pdf)
        return httpx.Response(200, text=html)

    fetcher = Fetcher(cache_dir=None, transport=httpx.MockTransport(handler), sleep=False)
    db = Database(":memory:")
    src = BangladeshBankSource()
    circs = intake_source(src, fetcher=fetcher, max_pages=1, max_pdfs=2, db=db)
    fetcher.close()
    assert len(circs) >= 1
    assert all(c.source == "bangladesh-bank" for c in circs)
    assert all(c.id.startswith("c-") for c in circs)
    db.close()


def test_make_id_idempotent():
    src = BangladeshBankSource()
    a = src.make_id("12/2025", "http://x.pdf", readable="c-brpd-12-2025")
    b = src.make_id("12/2025", "http://x.pdf", readable="c-brpd-12-2025")
    assert a == b
    assert a.startswith("c-brpd-12-2025-")
