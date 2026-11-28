"""Encoding detection for Bangla PDF text layers.

Three cases the pipeline must distinguish (see PLAN.md → pipeline design):

1. Unicode Bangla (U+0980–U+09FF) — modern PDFs; use as-is.
2. Legacy Bijoy/ANSI encoded text — rendered with fonts such as SutonnyMJ or
   SolaimanLipi where byte/glyph codes do not correspond to Unicode code
   points. Needs conversion (see bijoy.py adapter).
3. No text layer at all — scanned images; needs OCR (optional extra).

The detector works at string level. For PDFs we additionally inspect the font
names used on the page (a strong hint: SutonnyMJ ⇒ Bijoy).

NOTE ON HONESTY: synthetic test fixtures are generated with a documented
legacy mapping, not a real Bijoy font (none is installed on this machine).
See tests/fixtures/README.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

BANGLA_RANGE = re.compile(r"[ঀ-৿]")
ENGLISH_ONLY = re.compile(r"[A-Za-z]")

# Bijoy classic encoding renders Bangla through legacy code pages: the bytes
# land in Latin-1 supplement / C1 control / private-use ranges where Unicode
# Bangla should be. High density of these in a "Bangla" document is the
# tell-tale sign (fonts such as SutonnyMJ are the other one).
LEGACY_SUSPECT = re.compile(
    "[-þͰ-Ͽ-]"
)
BIJOY_FONT_HINT = re.compile(r"sutonny|bijoy|solaiman|nikosh|ansi", re.I)

BIJOY_CONFIDENT_THRESHOLD = 0.15  # ≥15% suspect chars → Bijoy


@dataclass
class EncodingResult:
    kind: str  # "unicode_bangla" | "bijoy_like" | "latin" | "empty" | "unknown"
    bangla_ratio: float
    suspect_ratio: float
    font_hint: bool
    confidence: float = 1.0

    @property
    def is_bijoy(self) -> bool:
        return self.kind == "bijoy_like"


def detect_text_encoding(
    text: str, font_names: list[str] | None = None
) -> EncodingResult:
    """Classify a extracted text layer."""
    font_hint = any(BIJOY_FONT_HINT.search(f or "") for f in (font_names or []))
    stripped = text.strip()
    if not stripped:
        return EncodingResult("empty", 0.0, 0.0, font_hint, 1.0)

    total = len(stripped)
    bangla = len(BANGLA_RANGE.findall(stripped))
    suspect = len(LEGACY_SUSPECT.findall(stripped))
    bangla_ratio = bangla / total
    suspect_ratio = suspect / total

    if bangla_ratio >= 0.05 and suspect_ratio < 0.02:
        return EncodingResult(
            "unicode_bangla", bangla_ratio, suspect_ratio, font_hint, 0.95
        )
    if font_hint or suspect_ratio >= BIJOY_CONFIDENT_THRESHOLD:
        confidence = 0.9 if font_hint and suspect_ratio >= 0.05 else 0.7
        return EncodingResult("bijoy_like", bangla_ratio, suspect_ratio, font_hint, confidence)
    if bangla_ratio >= 0.01:
        # Some Bangla present but mixed with legacy-looking bytes
        if suspect_ratio >= 0.03:
            return EncodingResult("bijoy_like", bangla_ratio, suspect_ratio, font_hint, 0.6)
        return EncodingResult("unicode_bangla", bangla_ratio, suspect_ratio, font_hint, 0.8)
    if ENGLISH_ONLY.search(stripped):
        return EncodingResult("latin", bangla_ratio, suspect_ratio, font_hint, 0.9)
    return EncodingResult("unknown", bangla_ratio, suspect_ratio, font_hint, 0.5)
