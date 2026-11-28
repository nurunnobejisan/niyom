"""Relation pipeline: rules → LLM → human review queue.

    text ──rules──▶ accepted / needs_review
                └──llm (optional, MockLLM in tests)──▶ accepted / needs_review
    needs_review ──▶ review/queue.csv ──niyom review──▶ human verdicts

The pipeline never invents a target: an unresolved reference can only sit in
the review queue, never in the graph as a guessed edge.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from niyom.config import REVIEW_QUEUE
from niyom.models import Circular, Method, Relation, RelationType
from niyom.relations.llm import LLMClient, classify_candidate
from niyom.relations.resolve import _norm, resolve_reference
from niyom.relations.rules import extract_relations


def build_known_index(circulars: list[Circular]) -> dict[str, str]:
    """Lookup keys → circular id, used by the resolver."""
    known: dict[str, str] = {}
    for c in circulars:
        known[c.id] = c.id
        if c.number and c.date:
            dept_part = f"{c.department} {c.number} {c.date[:4]}".strip()
            known[_norm(dept_part)] = c.id
            known[_norm(f"{c.number} {c.date[:4]}")] = c.id
        if c.number:
            known[_norm(c.number)] = known.get(_norm(c.number), c.id)
        if c.title:
            known[_norm(c.title)] = c.id
            if c.title_bn:
                known[_norm(c.title_bn)] = c.id
            if c.title_en:
                known[_norm(c.title_en)] = c.id
    return known


@dataclass
class PipelineResult:
    accepted: list[Relation] = field(default_factory=list)
    needs_review: list[Relation] = field(default_factory=list)
    llm_calls: int = 0


def run_relations(
    circulars: list[Circular],
    llm: LLMClient | None = None,
    use_llm: bool = True,
    queue_path: Path | None = None,
) -> PipelineResult:
    """Run all extraction stages over a corpus of circulars with text."""
    known = build_known_index(circulars)
    result = PipelineResult()
    seen: set[tuple[str, str, str, str]] = set()

    for c in circulars:
        if not c.text:
            continue
        accepted, review = extract_relations(c.id, c.text, known)
        for bucket, rels in ((result.accepted, accepted), (result.needs_review, review)):
            for rel in rels:
                key = (rel.source_id, rel.relation.value, rel.target_ref, str(
                    rel.evidence[0].start if rel.evidence else -1
                ))
                if key not in seen:
                    seen.add(key)
                    bucket.append(rel)

        # Stage 2: LLM over the candidate refs the rules found (or all refs)
        if use_llm and llm is not None:
            candidates = {r.target_ref for r in accepted + review}
            for cand in sorted(candidates):
                llm_rels = classify_candidate(llm, c.id, c.text, cand)
                result.llm_calls += 1
                for rel in llm_rels:
                    if not rel.target_id:
                        rel.target_id = resolve_reference(rel.target_ref, c.text, known)
                    key = (rel.source_id, rel.relation.value, rel.target_ref, str(
                        rel.evidence[0].start if rel.evidence else -1
                    ))
                    if key in seen:
                        continue
                    seen.add(key)
                    if rel.confidence >= 0.7 and rel.target_id:
                        result.accepted.append(rel)
                    else:
                        result.needs_review.append(rel)

    if queue_path is not None and result.needs_review:
        append_queue(result.needs_review, queue_path)
    return result


# --- Human review queue -----------------------------------------------------

QUEUE_FIELDS = [
    "source_id", "relation", "target_ref", "target_id", "confidence",
    "method", "evidence_quote", "evidence_start", "evidence_end",
    "verdict", "reviewer", "note",
]


def append_queue(relations: list[Relation], path: Path = REVIEW_QUEUE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=QUEUE_FIELDS)
        if new_file:
            writer.writeheader()
        for rel in relations:
            ev = rel.evidence[0] if rel.evidence else None
            writer.writerow(
                {
                    "source_id": rel.source_id,
                    "relation": rel.relation.value,
                    "target_ref": rel.target_ref,
                    "target_id": rel.target_id,
                    "confidence": rel.confidence,
                    "method": rel.method.value,
                    "evidence_quote": ev.quote if ev else "",
                    "evidence_start": ev.start if ev else "",
                    "evidence_end": ev.end if ev else "",
                    "verdict": "",
                    "reviewer": "",
                    "note": "",
                }
            )


def read_queue(path: Path = REVIEW_QUEUE) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def apply_verdicts(
    rows: list[dict[str, str]],
) -> tuple[list[Relation], list[dict[str, str]]]:
    """Split reviewed queue rows into accepted relations + still-open rows."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    accepted: list[Relation] = []
    open_rows: list[dict[str, str]] = []
    for row in rows:
        verdict = (row.get("verdict") or "").strip().lower()
        if verdict in ("accept", "accepted", "yes", "ok"):
            try:
                rel = Relation(
                    source_id=row["source_id"],
                    relation=RelationType(row["relation"]),
                    target_ref=row.get("target_ref", ""),
                    target_id=row.get("target_id", ""),
                    confidence=float(row.get("confidence") or 0.8),
                    method=Method.HUMAN,
                    created_at=now,
                )
            except (KeyError, ValueError):
                open_rows.append(row)
                continue
            if row.get("evidence_quote"):
                from niyom.models import Evidence

                rel.evidence = [
                    Evidence(
                        start=int(row.get("evidence_start") or 0),
                        end=int(row.get("evidence_end") or 0),
                        quote=row["evidence_quote"],
                    )
                ]
            accepted.append(rel)
        elif verdict in ("reject", "rejected", "no", "wrong"):
            continue  # dropped
        else:
            open_rows.append(row)
    return accepted, open_rows


def relation_to_jsonl(relations: list[Relation]) -> str:
    return "\n".join(
        json.dumps(r.to_dict(), ensure_ascii=False) for r in relations
    )
