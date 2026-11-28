"""Resolve a free-text circular reference to a known circular id.

Resolution strategy (in order, first hit wins):

1. Exact id match ("c-brpd-12-2025" appearing verbatim).
2. Normalized "dept-number-year" match against known ids
   ("BRPD Circular No. 12/2025" → c-brpd-12-2025).
3. Number + year match when unique across the corpus.
4. Title fuzzy containment against known titles (normalized, casefolded).

Returns "" when unambiguous resolution is impossible — unresolved references
stay in the review queue instead of becoming wrong edges (hard rule: never
fabricate relations).
"""

from __future__ import annotations

import re
import unicodedata

from niyom.metadata.dates import to_ascii_digits


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKC", to_ascii_digits(text or "")).lower()
    t = re.sub(r"[^0-9a-zঀ-৿]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _number_year(ref: str) -> tuple[str, str]:
    """Pull (number, year) out of a reference like 'BRPD Circular No. 12/2025'."""
    t = to_ascii_digits(ref)
    year_m = re.search(r"\b(19|20)\d{2}\b", t)
    year = year_m.group(0) if year_m else ""
    num_m = re.search(
        r"(?:no\.?|number|#)?\s*(\d+(?:\s*[./-]\s*\d+)*)", t, re.I
    )
    number = re.sub(r"\s+", "", num_m.group(1)) if num_m else ""
    return number, year


def resolve_reference(ref: str, text: str, known: dict[str, str]) -> str:
    """Resolve `ref` (found inside `text`) to one of the keys of `known`.

    `known` maps normalized lookup keys → circular id. Callers build it from
    the corpus (see pipeline.build_known_index).
    """
    if not ref:
        return ""
    norm_ref = _norm(ref)
    # 1. verbatim id
    if ref in known:
        return known[ref]
    if norm_ref in known:
        return known[norm_ref]

    number, year = _number_year(ref)
    if not number:
        return ""

    # 2. dept-number-year
    dept_m = re.search(r"\b([A-Z]{2,8})\b", ref.upper())
    dept = dept_m.group(1) if dept_m else ""
    if dept and year:
        key = _norm(f"{dept} {number} {year}")
        if key in known:
            return known[key]

    # 3. number + year, only if unique
    if year:
        matches = {
            cid for key, cid in known.items()
            if number.replace(" ", "") in key and year in key
        }
        if len(matches) == 1:
            return matches.pop()

    # 4. title containment (ref includes a distinctive title phrase)
    if len(norm_ref) >= 12:
        matches = {
            cid for key, cid in known.items()
            if key and (key in norm_ref or norm_ref in key)
        }
        if len(matches) == 1:
            return matches.pop()
    return ""
