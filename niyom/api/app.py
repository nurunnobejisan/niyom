"""Read-only REST API (FastAPI).

Endpoints:
    GET /health
    GET /stats
    GET /search?q=...&as_of=...&limit=...&department=...&topic=...
    GET /circulars/{id}
    GET /circulars/{id}/relations
    GET /circulars/{id}/status?date=YYYY-MM-DD
    GET /circulars/{id}/chain
    GET /as-of/{date}?topic=...&department=...
    GET /whats-new?since=YYYY-MM-DD
    GET /topics
    GET /topics/{slug}

Every response carries the disclaimer and, for anything derived from a
circular, its source URLs. The app is strictly read-only and serves the
SQLite artifact bundled next to the deployment package.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query

from niyom.config import DISCLAIMER
from niyom.core import Niyom

VERSION = "0.5.0"


def create_app(db_path: str | Path | None = None) -> FastAPI:
    app = FastAPI(
        title="Niyom API",
        description=(
            "Open, time-aware knowledge graph of Bangladesh Bank & BFIU circulars. "
            + DISCLAIMER
        ),
        version=VERSION,
        docs_url="/docs",
        redoc_url=None,
    )

    def get_niyom() -> Niyom:
        try:
            return Niyom.load(db_path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    def wrap(payload: Any) -> dict[str, Any]:
        return {
            "disclaimer": DISCLAIMER,
            "data": payload,
        }

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": VERSION}

    @app.get("/stats")
    def stats() -> dict[str, Any]:
        with get_niyom() as n:
            return wrap(n.stats())

    @app.get("/search")
    def search(
        q: str = Query(..., min_length=1, description="search query"),
        as_of: str = Query("", description="restrict to circulars issued on/before"),
        limit: int = Query(20, ge=1, le=100),
        department: str = "",
        topic: str = "",
    ) -> dict[str, Any]:
        with get_niyom() as n:
            hits = n.search(q, as_of=as_of, limit=limit,
                            department=department, topic=topic)
            return wrap([h.to_dict() for h in hits])

    @app.get("/circulars/{circular_id}")
    def get_circular(circular_id: str) -> dict[str, Any]:
        with get_niyom() as n:
            c = n.get(circular_id)
            if c is None:
                raise HTTPException(404, f"unknown circular: {circular_id}")
            d = c.to_dict()
            d["topics"] = n.db.topics_for(c.id)
            return wrap(d)

    @app.get("/circulars/{circular_id}/relations")
    def get_relations(circular_id: str) -> dict[str, Any]:
        with get_niyom() as n:
            if n.get(circular_id) is None:
                raise HTTPException(404, f"unknown circular: {circular_id}")
            rels = n.relations(circular_id)
            return wrap(
                {
                    "outgoing": [r.to_dict() for r in rels["outgoing"]],
                    "incoming": [r.to_dict() for r in rels["incoming"]],
                }
            )

    @app.get("/circulars/{circular_id}/status")
    def get_status(
        circular_id: str, date: str = Query(..., description="YYYY-MM-DD")
    ) -> dict[str, Any]:
        with get_niyom() as n:
            if n.get(circular_id) is None:
                raise HTTPException(404, f"unknown circular: {circular_id}")
            return wrap(n.status_as_of(circular_id, date).to_dict())

    @app.get("/circulars/{circular_id}/chain")
    def get_chain(circular_id: str) -> dict[str, Any]:
        with get_niyom() as n:
            if n.get(circular_id) is None:
                raise HTTPException(404, f"unknown circular: {circular_id}")
            return wrap({"chain": n.chain(circular_id)})

    @app.get("/as-of/{date}")
    def as_of(
        date: str, topic: str = "", department: str = ""
    ) -> dict[str, Any]:
        with get_niyom() as n:
            rows = n.as_of(date, topic=topic, department=department)
            return wrap(
                [
                    {
                        "id": c.id, "title": c.title, "date": c.date,
                        "department": c.department, "source_url": c.source_url,
                        "pdf_url": c.pdf_url,
                    }
                    for c in rows
                ]
            )

    @app.get("/whats-new")
    def whats_new(since: str = Query(..., description="YYYY-MM-DD"),
                  limit: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
        with get_niyom() as n:
            rows = n.whats_new(since, limit=limit)
            return wrap(
                [
                    {
                        "id": c.id, "title": c.title, "date": c.date,
                        "department": c.department, "source_url": c.source_url,
                        "pdf_url": c.pdf_url,
                    }
                    for c in rows
                ]
            )

    @app.get("/topics")
    def topics() -> dict[str, Any]:
        with get_niyom() as n:
            return wrap(n.topics())

    @app.get("/topics/{slug}")
    def topic(slug: str, as_of: str = "") -> dict[str, Any]:
        with get_niyom() as n:
            rows = n.by_topic(slug, as_of=as_of)
            return wrap(
                [
                    {
                        "id": c.id, "title": c.title, "date": c.date,
                        "department": c.department, "source_url": c.source_url,
                    }
                    for c in rows
                ]
            )

    return app


# Default app instance for `uvicorn niyom.api.app:app` and for Mangum.
app = create_app()
