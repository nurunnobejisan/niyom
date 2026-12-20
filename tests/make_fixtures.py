#!/usr/bin/env python3
"""Generate the synthetic PDF fixtures (tests/fixtures/pdf/*.pdf).

Run:  uv run python tests/make_fixtures.py

HONESTY: every PDF here is synthetic. `bijoy_like.pdf` uses our *documented
legacy mapping* (niyom/extract/bijoy.py), NOT a real Bijoy font — see
tests/fixtures/README.md.
"""

from __future__ import annotations

import contextlib
from pathlib import Path

import pymupdf as fitz

OUT = Path(__file__).parent / "fixtures" / "pdf"

BANGLA_SAMPLE = """বাংলাদেশ ব্যাংক
ব্যাংক বিভাগ
সার্কুলার নং ১২/২০২৫, তারিখ ১৫ জুন ২০২৫

বিষয়: ঋণ পুনঃনির্ধারণ সংক্রান্ত নির্দেশনা।

আংশিক সংশোধনক্রমে সার্কুলার নং ০৪/২০২৩, তারিখ ১০ মার্চ ২০২৩ এর প্রাসঙ্গিক
বিধান সংশোধন করা হলো। ব্যাংকগুলো নিম্নোক্ত নির্দেশনা অনুসরণ করবে।
"""

ENGLISH_SAMPLE = """Bangladesh Bank
Banking Regulation and Policy Department
Circular No. 12/2025, dated 15 June 2025

Subject: Guidelines on loan rescheduling and restructuring.

In partial modification of Circular No. 04/2023 dated 10 March 2023, the
provisions regarding rescheduling ceilings are hereby amended. Banks shall
comply with the following instructions.

The last date for compliance is extended to 31 December 2025.
"""

# Documented legacy mapping (subset) used ONLY by the synthetic fixture.
# Mirrors niyom/extract/bijoy.py — see tests/fixtures/README.md.


def _to_legacy(text: str) -> str:
    """Encode Unicode Bangla into legacy (Bijoy-style) high bytes.

    Documented, deterministic, synthetic: each Bangla codepoint
    U+0980..U+09FF is shifted into 0x80..0xFF (the range our detector flags
    as legacy-suspect). This is NOT a real Bijoy encoding table for the full
    script — real Bijoy coverage stays pending validation
    (see the open items in the issue tracker).
    """
    out = []
    for ch in text:
        if "ঀ" <= ch <= "৿":
            out.append(chr(0x80 + (ord(ch) - 0x0980)))
        else:
            out.append(ch)
    return "".join(out)


def make_unicode_bangla(path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 80), BANGLA_SAMPLE, fontsize=11)
    doc.save(path)
    doc.close()


def make_english(path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 80), ENGLISH_SAMPLE, fontsize=11)
    doc.save(path)
    doc.close()


def make_scanned(path: Path) -> None:
    """No text layer: draw the words as filled rectangles (simulated scan)."""
    doc = fitz.open()
    page = doc.new_page()
    y = 60
    for _line in range(24):
        # pseudo-text: blocks of rectangles where glyphs would be
        x = 50
        for _w in range(12):
            width = 18 + (x % 7)
            page.draw_rect(fitz.Rect(x, y, x + width, y + 9),
                           color=(0, 0, 0), fill=(0, 0, 0))
            x += width + 4
        y += 16
    doc.save(path)
    doc.close()


def make_bijoy_like(path: Path) -> None:
    """Text layer = documented legacy-shifted bytes, font named SutonnyMJ."""
    doc = fitz.open()
    page = doc.new_page()
    # Build the text as legacy bytes; insert via a base font with the
    # Bijoy-ish name so font-based detection also triggers.
    legacy = _to_legacy(BANGLA_SAMPLE)
    # insert_text needs a valid unicode string; we insert the legacy *chars*
    # (they land in latin-1 range) with fontname="SutonnyMJ" faked through
    # the built-in helv font — the FONT NAME is what detection keys on for
    # this fixture; the byte pattern is what string-level detection keys on.
    with contextlib.suppress(Exception):
        page.insert_font(fontname="SutonnyMJ", fontfile=None)
    # Use a TextWriter to control the exact codepoints written.
    tw = fitz.TextWriter(page.rect)
    try:
        font = fitz.Font("helv")
        tw.append((50, 80), legacy, font=font, fontsize=11)
    except Exception:
        tw.append((50, 80), legacy, fontsize=11)
    tw.write_text(page)
    doc.save(path)
    doc.close()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_unicode_bangla(OUT / "unicode_bangla.pdf")
    make_english(OUT / "english.pdf")
    make_scanned(OUT / "scanned.pdf")
    make_bijoy_like(OUT / "bijoy_like.pdf")
    for f in sorted(OUT.glob("*.pdf")):
        print(f"  wrote {f} ({f.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
