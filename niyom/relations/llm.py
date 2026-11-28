"""Stage 2: LLM classification of candidate relation pairs.

Design rules (PLAN.md):
  * the LLM sits behind an interface; tests and CI use MockLLM only —
    no paid API is ever called from tests
  * output must be strict JSON validated against a schema
  * the output MUST carry an evidence span (character offsets into the source
    text). Output without valid evidence is rejected — hard rule
  * the model proposes, the pipeline disposes: results keep method="llm" and
    confidence, and low confidence still goes to human review
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from niyom.models import Evidence, Method, Relation, RelationType

SYSTEM_PROMPT = (
    "You classify relations between Bangladesh Bank circulars. "
    "Reply with ONLY a JSON object matching the schema. "
    "Every relation MUST include an evidence span: start and end character "
    "offsets into the provided source text, and the exact quote at that span. "
    "If you are not sure, return an empty relations list."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "relations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "relation": {
                        "type": "string",
                        "enum": [r.value for r in RelationType],
                    },
                    "target_ref": {"type": "string"},
                    "affected_section": {"type": "string"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "evidence": {
                        "type": "object",
                        "properties": {
                            "start": {"type": "integer"},
                            "end": {"type": "integer"},
                            "quote": {"type": "string"},
                        },
                        "required": ["start", "end", "quote"],
                    },
                },
                "required": ["relation", "target_ref", "confidence", "evidence"],
            },
        }
    },
    "required": ["relations"],
}


class LLMClient(Protocol):
    """Anything that can answer a chat prompt with text."""

    def complete(self, system: str, user: str) -> str: ...


@dataclass
class MockLLM:
    """Deterministic offline stand-in used by tests and CI.

    Replies with a canned JSON payload. `responses` may be keyed by a substring
    of the user prompt for per-case control.
    """

    responses: dict[str, Any] = field(default_factory=dict)
    default: dict[str, Any] = field(
        default_factory=lambda: {"relations": []}
    )
    calls: int = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        for key, payload in self.responses.items():
            if key in user:
                return json.dumps(payload, ensure_ascii=False)
        return json.dumps(self.default, ensure_ascii=False)


@dataclass
class HttpLLM:
    """Minimal chat-completions client (OpenAI-compatible). NOT used in tests.

    The author supplies the endpoint/key via environment at deploy time; the
    repository contains no secrets (hard rule).
    """

    endpoint: str
    api_key: str
    model: str = ""
    timeout: float = 60.0

    def complete(self, system: str, user: str) -> str:
        import os

        import httpx

        key = self.api_key or os.environ.get("NIYOM_LLM_API_KEY", "")
        if not key:
            raise RuntimeError("no LLM API key configured (set NIYOM_LLM_API_KEY)")
        resp = httpx.post(
            self.endpoint,
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0,
            },
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


def _extract_json(raw: str) -> dict[str, Any]:
    """Pull the first JSON object out of a model reply (tolerates fences)."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def validate_evidence(ev: dict[str, Any], source_text: str) -> Evidence | None:
    """Return an Evidence only if offsets are valid and the quote matches."""
    try:
        start = int(ev["start"])
        end = int(ev["end"])
        quote = str(ev["quote"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (0 <= start < end <= len(source_text)):
        return None
    if source_text[start:end] != quote:
        # allow whitespace-insensitive match (models often squeeze spaces)
        span = re.sub(r"\s+", " ", source_text[start:end]).strip()
        if span != re.sub(r"\s+", " ", quote).strip():
            return None
    return Evidence(start=start, end=end, quote=source_text[start:end])


def classify_candidate(
    llm: LLMClient,
    circular_id: str,
    source_text: str,
    candidate_ref: str,
) -> list[Relation]:
    """Ask the LLM to classify one candidate pair; reject invalid output."""
    user = (
        f"Source circular id: {circular_id}\n"
        f"Candidate referenced circular: {candidate_ref}\n"
        f"Source text (offsets refer to this text):\n---\n{source_text}\n---\n"
        "Classify the relation(s) between the source and the candidate."
    )
    raw = llm.complete(SYSTEM_PROMPT, user)
    try:
        payload = _extract_json(raw)
    except (json.JSONDecodeError, ValueError):
        return []
    relations = payload.get("relations")
    if not isinstance(relations, list):
        return []
    out: list[Relation] = []
    for item in relations:
        if not isinstance(item, dict):
            continue
        try:
            rtype = RelationType(str(item["relation"]))
        except ValueError:
            continue
        ev = validate_evidence(item.get("evidence") or {}, source_text)
        if ev is None:
            continue  # no valid evidence → reject (hard rule)
        conf = float(item.get("confidence", 0))
        conf = max(0.0, min(1.0, conf))
        out.append(
            Relation(
                source_id=circular_id,
                relation=rtype,
                target_ref=str(item.get("target_ref", candidate_ref)),
                evidence=[ev],
                confidence=conf,
                method=Method.LLM,
                affected_section=str(item.get("affected_section", "")),
            )
        )
    return out
