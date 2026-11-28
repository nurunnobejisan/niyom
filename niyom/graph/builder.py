"""Graph model: nodes = circulars, edges = typed relations with provenance.

`status_as_of(circular_id, date)` answers the核心 question:

    "What was the rule on X *today*?" / "What was it on 30 June 2025?"

Semantics
---------
For a circular C and a date D (C issued on or before D):

  * an outgoing REPEALS/SUPERSEDES from C with effective_date ≤ D
      → C's status on D is repealed/superseded (the chain continues)
  * an incoming REPEALS/SUPERSEDES/AMENDS targeted AT C with effective_date ≤ D
      → C's status is amended/repealed/superseded
  * otherwise → in_force

`chain` returns the causal sequence of circular ids (what amended → what) so
the UI can draw a timeline. Effective date defaults to the *target's* issue
date when the relation itself carries none (documented approximation).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from niyom.models import Circular, Relation, RelationType, Status, StatusView

# Edge types that change force-status when they point at a circular
KILLING_EDGES: dict[RelationType, Status] = {
    RelationType.REPEALS: Status.REPEALED,
    RelationType.SUPERSEDES: Status.SUPERSEDED,
    RelationType.AMENDS: Status.AMENDED,
}

# Follow these outgoing edges to walk the chain forward in time
FORWARD_TYPES = {
    RelationType.AMENDS,
    RelationType.SUPERSEDES,
    RelationType.REPEALS,
    RelationType.EXTENDS_DEADLINE,
    RelationType.CLARIFIES,
}


@dataclass
class Graph:
    """In-memory view built from the stored relations + circulars."""

    circulars: dict[str, Circular] = field(default_factory=dict)
    outgoing: dict[str, list[Relation]] = field(default_factory=dict)
    incoming: dict[str, list[Relation]] = field(default_factory=dict)

    @classmethod
    def build(
        cls,
        circulars: list[Circular],
        relations: list[Relation],
        require_evidence: bool = True,
    ) -> Graph:
        """Assemble the graph.

        Hard rule: a relation without evidence is dropped when
        `require_evidence` (default) — no evidence, no edge.
        """
        g = cls(circulars={c.id: c for c in circulars})
        for rel in relations:
            if require_evidence and not rel.evidence:
                continue
            if not rel.target_id:
                continue
            g.outgoing.setdefault(rel.source_id, []).append(rel)
            g.incoming.setdefault(rel.target_id, []).append(rel)
        return g

    # -- queries -------------------------------------------------------------
    def edges_from(self, circular_id: str) -> list[Relation]:
        return sorted(
            self.outgoing.get(circular_id, []),
            key=lambda r: (r.relation.value, r.target_id),
        )

    def edges_to(self, circular_id: str) -> list[Relation]:
        return sorted(
            self.incoming.get(circular_id, []),
            key=lambda r: (r.relation.value, r.source_id),
        )

    def status_as_of(self, circular_id: str, date: str) -> StatusView:
        """Status of `circular_id` on `date` (ISO YYYY-MM-DD), plus the chain."""
        c = self.circulars.get(circular_id)
        if c is None:
            return StatusView(
                circular_id=circular_id, as_of=date, status=Status.IN_FORCE,
                reason="unknown circular",
            )
        if c.date and c.date > date:
            return StatusView(
                circular_id=circular_id, as_of=date, status=Status.IN_FORCE,
                reason="not yet issued on this date",
            )

        best: tuple[Status, str, str] | None = None  # (status, other_id, reason)
        # Incoming killing edges: someone repealed/amended/superseded THIS one
        for rel in self.incoming.get(circular_id, []):
            eff = self._effective_date(rel)
            if rel.relation in KILLING_EDGES and eff and eff <= date:
                status = KILLING_EDGES[rel.relation]
                if best is None or _rank(status) > _rank(best[0]):
                    best = (status, rel.source_id, f"{rel.relation.value} by {rel.source_id}")
        # Outgoing killing edges: THIS one repealed/superseded another —
        # it remains in force itself unless it was in turn repealed (above)
        chain = self._chain_forward(circular_id, date)
        status = best[0] if best else Status.IN_FORCE
        reason = best[2] if best else "no killing relation on or before this date"
        return StatusView(
            circular_id=circular_id,
            as_of=date,
            status=status,
            chain=chain,
            superseded_by=best[1] if best else "",
            reason=reason,
        )

    def chain(self, circular_id: str, max_depth: int = 25) -> list[str]:
        """The amendment chain: circular → what touched it → ... (causal order)."""
        if circular_id not in self.circulars:
            return []
        ordered: list[str] = []
        seen: set[str] = set()

        def walk_back(cid: str) -> None:
            parents = [
                r.source_id for r in self.incoming.get(cid, [])
                if r.relation in KILLING_EDGES and r.source_id in self.circulars
            ]
            for p in sorted(set(parents)):
                if p not in seen:
                    seen.add(p)
                    walk_back(p)
                    ordered.append(p)

        walk_back(circular_id)
        ordered.append(circular_id)

        def walk_forward(cid: str) -> None:
            children = [
                r.target_id for r in self.outgoing.get(cid, [])
                if r.relation in FORWARD_TYPES and r.target_id in self.circulars
            ]
            for ch in sorted(set(children)):
                if ch not in seen:
                    seen.add(ch)
                    ordered.append(ch)
                    walk_forward(ch)

        walk_forward(circular_id)
        return ordered[:max_depth]

    def _chain_forward(self, circular_id: str, date: str) -> list[str]:
        """Chain restricted to edges effective on/before `date`."""
        seen: list[str] = [circular_id]
        frontier = [circular_id]
        while frontier and len(seen) < 25:
            nxt: list[str] = []
            for cid in frontier:
                for rel in self.outgoing.get(cid, []):
                    if rel.relation not in FORWARD_TYPES or not rel.target_id:
                        continue
                    eff = self._effective_date(rel)
                    if eff and eff <= date and rel.target_id not in seen:
                        seen.append(rel.target_id)
                        nxt.append(rel.target_id)
            frontier = nxt
        return seen

    def _effective_date(self, rel: Relation) -> str:
        """Effective date of a relation.

        Explicit `rel.effective_date` when present; otherwise the *source*
        circular's issue date — an amendment takes effect when the amending
        circular is issued (documented approximation — PLAN.md → data model).
        """
        if rel.effective_date:
            return rel.effective_date
        source = self.circulars.get(rel.source_id)
        return source.date if source else ""


def _rank(status: Status) -> int:
    return {Status.IN_FORCE: 0, Status.AMENDED: 1, Status.SUPERSEDED: 2,
            Status.REPEALED: 3}[status]


def relation_is_on(date: str, effective: str | None) -> bool:
    if not effective:
        return True
    return effective <= date


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
