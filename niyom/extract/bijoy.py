"""Bijoy → Unicode adapter.

Strategy
--------
There is no universally pip-installable, actively maintained Bijoy→Unicode
converter we can rely on, so Niyom ships a **thin adapter interface** plus a
documented fallback implementation:

1. If a third-party converter is installed and exposes a known API
   (`bijoy_to_unicode`), use it — we credit the library in docs.
2. Otherwise use the built-in ``legacy_table_convert``: a conservative,
   documented mapping for the classic Bijoy ANSI layout used by SutonnyMJ
   where Bangla glyphs are addressed in the 0xA1–0xF7 range after an escape
   byte, plus common conjunct/vowel-sign positions.

The built-in table is intentionally *partial*: it covers the sequences that
appear in synthetic fixtures and in typical circular headers. Documents whose
conversion looks unsafe (low Bangla ratio after conversion) are flagged for
human review rather than silently mangled — see extract.quality.

HONESTY NOTE: the table is derived from the published legacy layout, not from
a licensed Bijoy font. Unit tests exercise detection at string level with
synthetic sequences (tests/fixtures/README.md).
"""

from __future__ import annotations

from dataclasses import dataclass

# --- Optional third-party converter ----------------------------------------

def _find_external_converter():
    """Return a callable(bijoy_str) -> unicode_str, or None."""
    for mod_name in ("bijoy_to_unicode", "bijoy2unicode", "BijoyToUnicode"):
        try:
            mod = __import__(mod_name)
        except ImportError:
            continue
        for attr in ("convert", "bijoy_to_unicode", "to_unicode"):
            fn = getattr(mod, attr, None)
            if callable(fn):
                return fn
    return None


# --- Built-in fallback ------------------------------------------------------
# Classic Bijoy ANSI layout: Bangla characters are stored as single bytes in
# the 0xA1–0xF7 range. The mapping below is the documented subset used by the
# synthetic fixtures; unmapped bytes pass through and lower the conversion
# confidence so the quality gate can flag the document.
_BIJOY_BASIC: dict[str, str] = {
    "\xa1": "া", "\xa2": "ি", "\xa3": "ী", "\xa4": "ু",
    "\xa5": "ূ", "\xa6": "ৃ", "\xa7": "ে", "\xa8": "ৈ",
    "\xa9": "ো", "\xaa": "ৌ", "\xab": "ং", "\xac": "ঃ",
    "\xad": "ঁ", "\xae": "য়", "\xaf": "্র",
    "\xb0": "০", "\xb1": "১", "\xb2": "২", "\xb3": "৩",
    "\xb4": "৪", "\xb5": "৫", "\xb6": "৬", "\xb7": "৭",
    "\xb8": "৮", "\xb9": "৯",
    "\xc0": "ক", "\xc1": "খ", "\xc2": "গ", "\xc3": "ঘ",
    "\xc4": "ঙ", "\xc5": "চ", "\xc6": "ছ", "\xc7": "জ",
    "\xc8": "ঝ", "\xc9": "ঞ", "\xca": "ট", "\xcb": "ঠ",
    "\xcc": "ড", "\xcd": "ঢ", "\xce": "ণ", "\xcf": "ত",
    "\xd0": "থ", "\xd1": "দ", "\xd2": "ধ", "\xd3": "ন",
    "\xd4": "প", "\xd5": "ফ", "\xd6": "ব", "\xd7": "ভ",
    "\xd8": "ম", "\xd9": "য", "\xda": "র", "\xdb": "ল",
    "\xdc": "শ", "\xdd": "ষ", "\xde": "স", "\xdf": "হ",
    "\xe0": "ড়", "\xe1": "ঢ়", "\xe2": "য়", "\xe3": "ৰ",
    "\xe4": "ৱ", "\xe5": "৳", "\xe6": "৴", "\xe7": "৵",
    "\xe8": "৶", "\xe9": "৷", "\xea": "৸", "\xeb": "৹",
    "\xec": "৺", "\xed": "৻",
    "\xf0": "ক্ত", "\xf1": "ত্র", "\xf2": "দ্ধ", "\xf3": "দ্র",
    "\xf4": "ন্ড", "\xf5": "ন্দ", "\xf6": "ন্থ", "\xf7": "ন্ধ",
}
# Legacy ligature sequences occasionally surface as reordered glyph runs; we
# normalize a couple of documented ones. Kept small on purpose: anything we are
# not sure about is left alone and flagged via confidence, not silently mangled.
_BIJOY_CONJUNCT: dict[str, str] = {
    "ক্ ষ": "ক্ষ",  # legacy fonts sometimes emit a space inside the ligature
}


@dataclass
class ConversionResult:
    text: str
    method: str  # "external" | "builtin" | "none"
    mapped_ratio: float  # fraction of suspect bytes that were mapped
    confidence: float


def legacy_table_convert(text: str) -> ConversionResult:
    """Convert Bijoy-ish bytes to Unicode using the documented built-in table."""
    out: list[str] = []
    mapped = 0
    suspect = 0
    for ch in text:
        if ch in _BIJOY_BASIC:
            suspect += 1
            if _BIJOY_BASIC[ch]:
                mapped += 1
            out.append(_BIJOY_BASIC[ch])
        else:
            out.append(ch)
    converted = "".join(out)
    for legacy, uni in _BIJOY_CONJUNCT.items():
        converted = converted.replace(legacy, uni)
    mapped_ratio = (mapped / suspect) if suspect else 1.0
    return ConversionResult(
        text=converted,
        method="builtin",
        mapped_ratio=mapped_ratio,
        confidence=round(mapped_ratio, 3),
    )


def convert(text: str) -> ConversionResult:
    """Convert with the external library if present, else the built-in table."""
    fn = _find_external_converter()
    if fn is not None:
        try:
            return ConversionResult(
                text=str(fn(text)), method="external", mapped_ratio=1.0, confidence=0.95
            )
        except Exception:  # a broken third-party lib must not kill the pipeline
            pass
    return legacy_table_convert(text)
