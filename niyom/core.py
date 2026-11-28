"""Public Python API.

    from niyom import Niyom
    n = Niyom.load()
    n.search("loan rescheduling", as_of="2025-06-30")
    n.status_as_of("c-brpd-12-2025", "2025-06-30")
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from niyom.config import DB_PATH, DISCLAIMER
from niyom.graph.builder import Graph
from niyom.models import Circular, Relation, StatusView
from niyom.search.engine import Searcher, SearchHit
from niyom.storage.db import Database
from niyom.storage.export import export_all


class Niyom:
    """Read-only facade over a Niyom database."""

    disclaimer: str = DISCLAIMER

    def __init__(self, db: Database) -> None:
        self.db = db
        self.searcher = Searcher(db)
        self._graph: Graph | None = None

    # -- construction --------------------------------------------------------
    @classmethod
    def load(cls, path: str | Path | None = None) -> Niyom:
        """Open the database (read-only). Creates nothing; raises if missing."""
        db_path = Path(path) if path else DB_PATH
        if str(db_path) != ":memory:" and not db_path.exists():
            raise FileNotFoundError(
                f"no Niyom database at {db_path} — run `niyom update` first"
            )
        return cls(Database(db_path, readonly=db_path != ":memory:"))

    @classmethod
    def create(cls, path: str | Path) -> Niyom:
        """Open (creating the schema if needed) for ingest work."""
        return cls(Database(path))

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> Niyom:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- search --------------------------------------------------------------
    def search(
        self,
        query: str,
        as_of: str = "",
        limit: int = 20,
        department: str = "",
        topic: str = "",
    ) -> list[SearchHit]:
        """BM25 search restricted to circulars issued on/before `as_of`."""
        return self.searcher.search(
            query, as_of=as_of, limit=limit, department=department, topic=topic
        )

    # -- documents -----------------------------------------------------------
    def get(self, circular_id: str) -> Circular | None:
        return self.db.get_circular(circular_id)

    def relations(self, circular_id: str) -> dict[str, list[Relation]]:
        return {
            "outgoing": self.db.relations_from(circular_id),
            "incoming": self.db.relations_to(circular_id),
        }

    # -- time travel ---------------------------------------------------------
    @property
    def graph(self) -> Graph:
        if self._graph is None:
            self._graph = Graph.build(
                list(self.db.all_circulars()), self.db.all_relations()
            )
        return self._graph

    def status_as_of(self, circular_id: str, date: str) -> StatusView:
        """in_force | amended | superseded | repealed on `date`, plus the chain."""
        return self.graph.status_as_of(circular_id, date)

    def chain(self, circular_id: str) -> list[str]:
        return self.graph.chain(circular_id)

    def as_of(self, date: str, topic: str = "", department: str = "") -> list[Circular]:
        """Everything in force (issued) on `date`, optionally filtered."""
        rows = self.db.circulars_as_of(date)
        if department:
            rows = [c for c in rows if c.department == department.upper()]
        if topic:
            rows = [c for c in rows if topic in self.db.topics_for(c.id)]
        return rows

    def whats_new(self, since: str, limit: int = 50) -> list[Circular]:
        return [
            c for c in self.db.circulars_as_of("9999-12-31") if c.date > since
        ][:limit]

    # -- topics --------------------------------------------------------------
    def topics(self) -> list[dict[str, Any]]:
        return self.db.topic_catalog()

    def by_topic(self, topic: str, as_of: str = "") -> list[Circular]:
        return self.db.circulars_for_topic(topic, as_of=as_of)

    # -- stats / export ------------------------------------------------------
    def stats(self) -> dict[str, Any]:
        return {
            "circulars": self.db.count_circulars(),
            "relations": self.db.count_relations(),
            "relations_by_rule": self.db.count_relations("rule"),
            "relations_by_llm": self.db.count_relations("llm"),
            "relations_by_human": self.db.count_relations("human"),
            "last_run": self.db.get_meta("last_pipeline_run", ""),
            "disclaimer": DISCLAIMER,
        }

    def export(self, out_dir: str | Path, formats: tuple[str, ...] = ("jsonl", "graphml")):
        return export_all(self.db, out_dir, formats=formats)
