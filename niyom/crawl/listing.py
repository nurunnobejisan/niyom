"""Parse Bangladesh Bank circular listing pages into ListingRow objects.

The live page (verified 2026-11-28) is a table with columns:
    Date | Title | English | Bangla
where "English"/"Bangla" cells contain a PDF download link or the text
"Not Available". Older rows are Bangla-only.

The parser is deliberately defensive: fixtures from saved pages, the English
site, the Bangla site, and minor markup drift must all work. Tests run against
saved HTML fixtures — never the network.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from niyom.models import ListingRow

# Broad date detection for listing columns (English + Bangla month names).
_DATE_HINT = re.compile(
    r"\d{1,2}\s+[A-Za-z\u0980-\u09FF]{3,}\s+\d{2,4}"  # "15 June 2025"
    r"|\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}"                # "10/03/2025"
    r"|\d{4}[/\-]\d{1,2}[/\-]\d{1,2}"                   # ISO
    r"|\d{1,2}\s+[A-Za-z\u0980-\u09FF]{3,},?\s*\d{4}"
)

NOT_AVAILABLE = re.compile(r"not available|প্রকাশিত নেই|নেই", re.I)

# Link text that indicates a download rather than a detail page
_PDF_HINT = re.compile(r"\.pdf|download|সংযোগ|here", re.I)

_DATE_RE = re.compile(
    r"(\d{1,2})[^\dA-Za-zก-ฺ]{1,3}(\d{1,2})[^\dA-Za-zก-ฺ]{1,3}(\d{2,4})"
)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _extract_date(cell_text: str) -> str:
    """Return raw date string as written (normalization happens in metadata)."""
    return _clean(cell_text)


def parse_listing_page(html: str, source_page: str = "") -> list[ListingRow]:
    """Extract listing rows from a saved BB circular listing page."""
    soup = BeautifulSoup(html, "lxml")
    rows: list[ListingRow] = []
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            if len(cells) < 2:
                continue
            texts = [_clean(c.get_text(" ", strip=True)) for c in cells]
            # Skip the header row
            if texts[0].lower() in ("date", "sl", "title", "তারিখ", "ক্রমিক"):
                continue
            # Column layouts seen: [date, title, english, bangla] or
            # [sl, date, title, english, bangla]
            if len(texts) >= 4 and _DATE_HINT.search(texts[0]):
                date_raw, title = texts[0], texts[1]
                eng_cell, bn_cell = cells[2], cells[3]
            elif len(texts) >= 5 and _DATE_HINT.search(texts[1]):
                date_raw, title = texts[1], texts[2]
                eng_cell, bn_cell = cells[3], cells[4]
            elif len(texts) >= 2 and _DATE_HINT.search(texts[0]):
                date_raw, title = texts[0], texts[1]
                eng_cell = bn_cell = cells[-1]
            else:
                continue
            if not title or NOT_AVAILABLE.search(title):
                continue
            english_url = _link_url(eng_cell, source_page)
            bangla_url = _link_url(bn_cell, source_page)
            # A cell whose text says "Not Available" carries no usable link
            eng_text = _clean(eng_cell.get_text(" ", strip=True))
            bn_text = _clean(bn_cell.get_text(" ", strip=True))
            if NOT_AVAILABLE.search(eng_text):
                english_url = None
            if NOT_AVAILABLE.search(bn_text):
                bangla_url = None
            pdf_url = english_url or bangla_url or ""
            rows.append(
                ListingRow(
                    title=title,
                    date_raw=date_raw,
                    url_pdf=pdf_url or None,
                    url_html=None,
                    english_available=english_url is not None,
                    bangla_available=bangla_url is not None,
                    source_page=source_page,
                )
            )
    return rows


def _link_url(cell, base: str) -> str | None:
    """First plausible download/detail link inside a cell."""
    for a in cell.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith("#"):
            continue
        if _PDF_HINT.search(href) or _PDF_HINT.search(a.get_text(" ", strip=True)):
            return urljoin(base, href) if base else href
    return None


def extract_next_pages(html: str, source_page: str) -> list[str]:
    """Pagination links on the listing page (resumable crawls walk these)."""
    soup = BeautifulSoup(html, "lxml")
    pages: list[str] = []
    for a in soup.find_all("a", href=True):
        text = a.get_text(" ", strip=True)
        if re.fullmatch(r"(next|»|>|\d+|পরবর্তী)", text, re.I):
            url = urljoin(source_page, a["href"].strip())
            if url != source_page and url not in pages:
                pages.append(url)
    return pages
