"""Search: BM25 (FTS5) default, optional hybrid with local embeddings.

All queries accept `as_of=` so a search can be answered "as it stood on
30 June 2025". Embeddings are an optional extra (`[embeddings]`) — when the
extra or its model is unavailable, search transparently falls back to BM25.
Tests never load a model.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from niyom.storage.db import Database


@dataclass
class SearchHit:
    id: str
    title: str
    date: str
    department: str
    doc_type: str
    source_url: str
    pdf_url: str
    snippet: str = ""
    score: float = 0.0
    method: str = "bm25"
    topics: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "date": self.date,
            "department": self.department,
            "doc_type": self.doc_type,
            "source_url": self.source_url,
            "pdf_url": self.pdf_url,
            "snippet": self.snippet,
            "score": self.score,
            "method": self.method,
            "topics": self.topics,
        }


def _to_hit(row: dict[str, Any]) -> SearchHit:
    return SearchHit(
        id=row.get("id", ""),
        title=row.get("title") or row.get("title_bn") or row.get("title_en", ""),
        date=row.get("date", ""),
        department=row.get("department", ""),
        doc_type=row.get("doc_type", ""),
        source_url=row.get("source_url", ""),
        pdf_url=row.get("pdf_url", ""),
        snippet=row.get("snip", "") or row.get("text", "")[:200],
        score=float(row.get("rank", row.get("score", 0.0))),
    )


class Searcher:
    def __init__(self, db: Database, hybrid: bool = False) -> None:
        self.db = db
        self.hybrid = hybrid
        self._embedder = None
        if hybrid:
            self._embedder = _try_load_embedder()

    def search(
        self,
        query: str,
        as_of: str = "",
        limit: int = 20,
        department: str = "",
        topic: str = "",
    ) -> list[SearchHit]:
        rows = self.db.search(
            query, as_of=as_of, limit=limit, department=department, topic=topic
        )
        hits = [_to_hit(r) for r in rows]
        for h in hits:
            h.topics = self.db.topics_for(h.id)
        if self.hybrid and self._embedder is not None and len(hits) < limit:
            hits = self._merge_embeddings(query, hits, as_of, limit, department, topic)
        return hits

    def _merge_embeddings(
        self,
        query: str,
        bm25_hits: list[SearchHit],
        as_of: str,
        limit: int,
        department: str,
        topic: str,
    ) -> list[SearchHit]:
        """Blend semantic neighbours into BM25 results (Reciprocal Rank Fusion)."""
        import numpy as np

        assert self._embedder is not None
        sem_ids = self._semantic_ids(query, as_of, limit * 2, department, topic)
        fused: dict[str, float] = {}
        order: dict[str, SearchHit] = {h.id: h for h in bm25_hits}
        for rank, h in enumerate(bm25_hits, start=1):
            fused[h.id] = fused.get(h.id, 0.0) + 1.0 / (60 + rank)
        for rank, cid in enumerate(sem_ids, start=1):
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (60 + rank)
            if cid not in order:
                c = self.db.get_circular(cid)
                if c:
                    order[cid] = SearchHit(
                        id=c.id, title=c.title or c.title_en or c.title_bn,
                        date=c.date, department=c.department,
                        doc_type=c.doc_type.value, source_url=c.source_url,
                        pdf_url=c.pdf_url, method="embedding",
                    )
        ranked = sorted(fused.items(), key=lambda kv: -kv[1])[:limit]
        out: list[SearchHit] = []
        for cid, score in ranked:
            hit = order.get(cid)
            if hit:
                hit.score = round(float(np.float32(score)), 5)
                out.append(hit)
        return out

    def _semantic_ids(
        self, query: str, as_of: str, limit: int, department: str, topic: str
    ) -> list[str]:
        import numpy as np

        assert self._embedder is not None
        candidates = self.db.circulars_as_of(as_of) if as_of else list(
            self.db.all_circulars()
        )
        if department:
            candidates = [c for c in candidates if c.department == department.upper()]
        if topic:
            candidates = [c for c in candidates if topic in self.db.topics_for(c.id)]
        if not candidates:
            return []
        docs = [f"{c.title}\n{c.text[:1000]}" for c in candidates]
        qv = self._embedder.encode([query], normalize_embeddings=True)[0]
        dv = self._embedder.encode(docs, normalize_embeddings=True)
        sims = np.asarray(dv) @ np.asarray(qv)
        order = np.argsort(-sims)[:limit]
        return [candidates[int(i)].id for i in order]


def _try_load_embedder():
    """Load a local multilingual model if the extra is installed; else None."""
    try:
        from sentence_transformers import SentenceTransformer
    except Exception:
        return None
    try:
        return SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    except Exception:
        return None
