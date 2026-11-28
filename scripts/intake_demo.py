"""Demo: run the Bangladesh Bank source intake on recorded fixtures."""

from __future__ import annotations

import httpx
import json
from pathlib import Path

from niyom.crawl.client import Fetcher
from niyom.sources.bangladesh_bank import BangladeshBankSource
from niyom.sources.intake import intake_source
from niyom.storage.db import Database

FIXTURE = Path("tests/fixtures/html/listing_en.html")
PDF_FIXTURE = Path("tests/fixtures/pdf/unicode_bangla.pdf")


def main() -> None:
    html = FIXTURE.read_text(encoding="utf-8")
    pdf_bytes = PDF_FIXTURE.read_bytes()

    def handler(request):
        url = str(request.url)
        if url.endswith(".pdf"):
            return httpx.Response(200, content=pdf_bytes, headers={"content-type": "application/pdf"})
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    transport = httpx.MockTransport(handler)
    fetcher = Fetcher(cache_dir=None, transport=transport, sleep=False)
    db = Database(":memory:")
    source = BangladeshBankSource()
    circulars = intake_source(source, fetcher=fetcher, max_pages=1, max_pdfs=3, db=db)
    fetcher.close()

    # Show first 3 parsed circulars as JSON.
    out = [c.to_dict() for c in circulars[:3]]
    print(json.dumps(out, ensure_ascii=False, indent=2))
    db.close()


if __name__ == "__main__":
    main()
