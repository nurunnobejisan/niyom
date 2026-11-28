"""Digit and date normalization: Bangla/English digits, dual calendars.

Handles:
  * Bangla digits ০-৯ ↔ ASCII 0-9
  * English dates written as "15 June 2025", "15/06/2025", "2025-06-15"
  * Bangla dates written as "১৫ জুন ২০২৫", "১৫/০৬/২০২৫"
  * Bangla month names (Gregorian) and, when present, Bangla date headings
    "১৫ জুন, ২০২৫" / "১৫ জুলাই ২০২৫"

Bangla calendar (বাংলা পঞ্জিকা) dates such as "১ বৈশাখ ১৪৩২" are *detected*
but not converted — conversion needs an epoch convention we have not validated;
such dates are returned with calendar="bn" and no ISO date so downstream code
never silently guesses. See PLAN.md → open questions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

EN_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12, "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7,
    "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}

# Bengali month names as used on Bangladesh Bank headings (Gregorian calendar)
BN_MONTHS = {
    "জানুয়ারি": 1, "ফেব্রুয়ারি": 2, "মার্চ": 3, "এপ্রিল": 4, "মে": 5,
    "জুন": 6, "জুলাই": 7, "আগস্ট": 8, "সেপ্টেম্বর": 9, "অক্টোবর": 10,
    "নভেম্বর": 11, "ডিসেম্বর": 12,
    "জানু": 1, "ফেব": 2, "এপ্রি": 4,
    "সেপ": 9, "অক্টো": 10, "নভে": 11, "ডিসে": 12,
}

# Bangla-calendar month names — detection only (see module docstring)
BN_CAL_MONTHS = {
    "বৈশাখ", "জ্যৈষ্ঠ", "আষাঢ়", "শ্রাবণ", "ভাদ্র", "আশ্বিন", "কার্তিক",
    "অগ্রহায়ণ", "পৌষ", "মাঘ", "ফাল্গুন", "চৈত্র",
}


@dataclass
class ParsedDate:
    iso: str = ""  # YYYY-MM-DD when confidently parsed
    raw: str = ""
    calendar: str = "gregorian"  # gregorian | bn_calendar | unknown

    @property
    def ok(self) -> bool:
        return bool(self.iso)


def to_ascii_digits(text: str) -> str:
    return (text or "").translate(BANGLA_DIGITS)


def parse_date(raw: str) -> ParsedDate:
    """Parse a date string in either language into ISO (or report failure)."""
    if not raw:
        return ParsedDate()
    text = to_ascii_digits(raw).strip()
    text = re.sub(r"[,،]\s*", " ", text)
    text = re.sub(r"\s+", " ", text)

    # Already ISO-ish: 2025-06-15
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text)
    if m:
        return _mk(m.group(1), m.group(2), m.group(3), raw)

    # D/M/Y or D-M-Y
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b", text)
    if m:
        day, month, year = m.group(1), m.group(2), m.group(3)
        if len(year) == 2:
            year = f"20{year}"
        return _mk(year, month, day, raw)

    # 15 June 2025 / 15 jun 25
    m = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?\s+(\d{2,4})\b", text)
    if m:
        month = EN_MONTHS.get(m.group(2).lower())
        if month:
            year = m.group(3)
            if len(year) == 2:
                year = f"20{year}"
            return _mk(year, str(month), m.group(1), raw)

    # June 15, 2025
    m = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b", text)
    if m:
        month = EN_MONTHS.get(m.group(1).lower())
        if month:
            return _mk(m.group(3), str(month), m.group(2), raw)

    # Bangla: ১৫ জুন ২০২৫ (after digit translation: 15 জুন 2025)
    for bn_name, month in BN_MONTHS.items():
        m = re.search(rf"\b(\d{{1,2}})\s+{re.escape(bn_name)}\.?\s+(\d{{4}})\b", text)
        if m:
            return _mk(m.group(2), str(month), m.group(1), raw)

    # Bangla calendar date (detection only)
    for bn_cal in BN_CAL_MONTHS:
        if bn_cal in raw:
            return ParsedDate(raw=raw, calendar="bn_calendar")

    return ParsedDate(raw=raw, calendar="unknown")


def _mk(year: str, month: str, day: str, raw: str) -> ParsedDate:
    y, mo, d = int(year), int(month), int(day)
    if not (1 <= mo <= 12 and 1 <= d <= 31 and 1990 <= y <= 2100):
        return ParsedDate(raw=raw, calendar="unknown")
    return ParsedDate(iso=f"{y:04d}-{mo:02d}-{d:02d}", raw=raw)


# --- Effective-date extraction (English + Bangla) ----------------------------

_EFFECTIVE_EN = re.compile(
    r"(?:effective|applicable|with\s+effect)\s*(?:from|date|on)?\s*[:\-]?\s*"
    r"(\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{2,4}|\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|\d{4}[/\-]\d{1,2}[/\-]\d{1,2})",
    re.I,
)
_EFFECTIVE_BN = re.compile(
    r"(?:কার্যকর(?:\s+তারিখ)?|কার্যকর\s+হবে|তারিখ\s+হতে|কার্যকর\s+হইবে)\s*[:\-]?\s*"
    r"(\d{1,2}\s+[\u0980-\u09FF]{3,}\.?\s+\d{2,4}|\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4})",
    re.I,
)


def extract_effective_date(text: str) -> str:
    """Best-effort ISO effective date from a circular's text. '' when not found."""
    if not text:
        return ""
    for pat in (_EFFECTIVE_EN, _EFFECTIVE_BN):
        m = pat.search(text)
        if m:
            pd = parse_date(m.group(1))
            if pd.iso:
                return pd.iso
    return ""
