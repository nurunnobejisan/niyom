"""Metadata parser: department codes, circular numbers, titles, doc type.

Input: raw listing row + (optional) extracted text. Output: a `Circular`.
Everything is regex/rule based and unit-tested; nothing here calls the network.
"""

from __future__ import annotations

import re
import unicodedata

from niyom.metadata.dates import ParsedDate, parse_date, to_ascii_digits
from niyom.models import Circular, DocType, ListingRow

# Department codes published by Bangladesh Bank (both BB and BFIU listings)
DEPARTMENT_CODES = [
    "BRPD", "FEPD", "DOS", "MPD", "SMESPD", "DFIM", "PSD", "BFIU", "DBPD",
    "IDPMD", "SCBD", "BPRD", "RCC", "PD", "LEG", "ITD", "CSOD", "FID",
    "BRPPD", "EXIM", "CPCD", "BIBM",
]
_DEPT_RE = re.compile(r"\b(" + "|".join(DEPARTMENT_CODES) + r")\b", re.I)

# "BRPD ... Circular No. 12 ...", "সার্কুলার নং ১২/২০২৫"
_CIRCULAR_NO_EN = re.compile(
    r"(?:circular|master circular|circular letter)\s*(?:no\.?|number|#)?\s*"
    r"([0-9]+(?:[./-][0-9]+)*)",
    re.I,
)
_CIRCULAR_NO_BN = re.compile(
    r"(?:সার্কুলার|মাস্টার সার্কুলার)\s*(?:নং|নম্বর)?\s*([০-৯]+(?:[./-][০-৯]+)*)",
    re.I,
)
# Department abbreviation appearing at the start of a Bangla title line
_DEPT_PREFIX = re.compile(r"^\s*([A-Z]{2,8})\s*[:\-–]\s*")

# Titles often begin with the department name in Bangla
_BN_TITLE_CLEAN = re.compile(r"^\s*(?:প্রধান|কার্যালয়|বিভাগ)\s*[:\-–]\s*")


def extract_department(text: str, fallback: str = "") -> str:
    m = _DEPT_RE.search(text or "")
    if m:
        return m.group(1).upper()
    m = _DEPT_PREFIX.match(text or "")
    if m and m.group(1).upper() in DEPARTMENT_CODES:
        return m.group(1).upper()
    return fallback.upper()


def extract_circular_number(text: str) -> str:
    m = _CIRCULAR_NO_EN.search(text or "")
    if m:
        return to_ascii_digits(m.group(1)).strip()
    m = _CIRCULAR_NO_BN.search(text or "")
    if m:
        return to_ascii_digits(m.group(1)).strip()
    return ""


def clean_title(title: str) -> str:
    t = unicodedata.normalize("NFC", title or "")
    t = _DEPT_PREFIX.sub("", t)
    t = _BN_TITLE_CLEAN.sub("", t)
    return re.sub(r"\s+", " ", t).strip()


def detect_doc_type(text: str) -> DocType:
    return DocType.from_text(text or "")


def make_circular_id(number: str, date_iso: str, title: str, pdf_url: str) -> str:
    """Deterministic, human-readable id.

    Preference order: BR-{dept}-{number}-{year} is applied upstream; here we
    build a stable slug so re-crawls update rather than duplicate rows.
    """
    base = (number or "").strip()
    if base and date_iso:
        year = date_iso[:4]
        num = base.replace("/", "-")
        if year and year not in num:
            slug = re.sub(r"[^0-9A-Za-z]+", "-", f"{num}-{year}").strip("-").lower()
        else:
            slug = re.sub(r"[^0-9A-Za-z]+", "-", num).strip("-").lower()
        return f"c-{slug}"
    seed = pdf_url or title
    import hashlib

    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:10]
    return f"c-{digest}"


def parse_listing_row(row: ListingRow, text: str = "") -> Circular:
    """Build a Circular from a listing row (+ optional extracted document text)."""
    blob = f"{row.title}\n{text[:2000]}"
    date: ParsedDate = parse_date(row.date_raw)
    dept = extract_department(blob, fallback=row.department)
    number = extract_circular_number(blob)
    doc_type = detect_doc_type(row.title) or detect_doc_type(text[:500])
    languages: list[str] = []
    if row.bangla_available:
        languages.append("bn")
    if row.english_available:
        languages.append("en")
    title = clean_title(row.title)
    cid = make_circular_id(number, date.iso, title, row.url_pdf or "")
    if dept and number:
        num = number.replace("/", "-")
        year = date.iso[:4] if date.iso else ""
        if year and year not in num:
            cid = f"c-{dept}-{num}-{year}"
        else:
            cid = f"c-{dept}-{num}"
        cid = re.sub(r"[^0-9A-Za-z-]+", "-", cid).lower()
    return Circular(
        id=cid,
        title=title,
        title_bn=title if _looks_bangla(title) else "",
        title_en="" if _looks_bangla(title) else title,
        number=number,
        date=date.iso,
        department=dept,
        doc_type=doc_type,
        languages=languages or ["bn"],
        source_url=row.source_page,
        pdf_url=row.url_pdf or "",
        text=text,
        text_lang="bn" if _looks_bangla(text[:500]) else "en",
    )


def _looks_bangla(text: str) -> bool:
    if not text:
        return False
    bangla = sum(1 for ch in text if "ঀ" <= ch <= "৿")
    return bangla >= max(3, len(text) // 20)
