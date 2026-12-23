"""Rule-based relation extraction with evidence spans + reference resolution.

Stage 1 of the relation pipeline (see niyom.relations.pipeline):

  1. find every reference to another circular (patterns.REFERENCE_PATTERNS)
  2. pair each reference with the nearest relation cue (patterns.RELATION_CUES)
     within CUE_WINDOW characters
  3. emit a Relation whose evidence is the exact character span covering the
     cue + reference (hard rule: no evidence, no relation)
  4. resolve target_ref against known circular ids/titles (resolve.py)

Confidence is heuristic: cue strength × proximity. Anything below the review
threshold flows to the human queue rather than into the graph.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from niyom.metadata.dates import extract_effective_date
from niyom.models import Evidence, Method, Relation
from niyom.relations.patterns import CUE_WINDOW, REFERENCE_PATTERNS, RELATION_CUES, Cue
from niyom.relations.resolve import resolve_reference

# Below this confidence a relation goes to human review, not into the graph.
REVIEW_THRESHOLD = 0.6


def _normalize_ref(ref: str) -> str:
    return re.sub(r"\s+", " ", ref).strip().rstrip(",;:.")


def extract_relations(
    circular_id: str,
    text: str,
    known: dict[str, str] | None = None,
) -> tuple[list[Relation], list[Relation]]:
    """Return (accepted, needs_review) relations found by rules in `text`.

    `known` maps lowercase title -> circular id (optional; used by resolver).
    """
    if not text:
        return [], []
    accepted: list[Relation] = []
    needs_review: list[Relation] = []

    refs: list[tuple[int, int, str]] = []
    for pat in REFERENCE_PATTERNS:
        for m in pat.finditer(text):
            refs.append((m.start(), m.end(), _normalize_ref(m.group("ref"))))
    refs.sort()

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc_effective = extract_effective_date(text)
    seen: set[tuple[str, str, int]] = set()

    for start, end, ref in refs:
        # nearest cue before and after the reference
        best: tuple[float, re.Match[str], Cue] | None = None
        for cue in RELATION_CUES:
            for m in cue.pattern.finditer(text):
                dist = _gap(start, end, m.start(), m.end())
                if dist > CUE_WINDOW:
                    continue
                score = cue.confidence * (1.0 - dist / (CUE_WINDOW * 2))
                if best is None or score > best[0]:
                    best = (score, m, cue)
        if best is None:
            continue
        score, m, cue = best
        span_start = min(start, m.start())
        span_end = max(end, m.end())
        quote = text[span_start:span_end]
        if not quote.strip():
            continue
        key = (cue.relation.value, ref, span_start)
        if key in seen:
            continue
        seen.add(key)
        target_id = resolve_reference(ref, text, known or {})
        rel = Relation(
            source_id=circular_id,
            relation=cue.relation,
            target_ref=ref,
            target_id=target_id,
            evidence=[Evidence(start=span_start, end=span_end, quote=quote)],
            confidence=round(min(0.99, score + (0.1 if target_id else 0.0)), 3),
            method=Method.RULE,
            effective_date=doc_effective,
            created_at=now,
        )
        if rel.confidence >= REVIEW_THRESHOLD and target_id:
            accepted.append(rel)
        else:
            needs_review.append(rel)
    return accepted, needs_review


def _gap(s1: int, e1: int, s2: int, e2: int) -> int:
    """Distance between two spans (0 when they overlap or touch)."""
    if e1 <= s2:
        return s2 - e1
    if e2 <= s1:
        return s1 - e2
    return 0
