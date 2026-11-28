"""SQLite storage with FTS5 — the single portable artifact of Niyom.

Schema
------
circulars      one row per circular (metadata + extracted text)
relations      directed edges with evidence spans, confidence, provenance
topics         canonical bilingual topic slugs
circular_topics  m:n
circulars_fts  FTS5 external-content index over title/text (BM25 ranking)

The DB is opened read-only for queries and read-write for ingestion. Raw cache
files (PDFs) are never stored in the database or in git — only metadata, source
URLs, extracted text, and content hashes (see DATA_STATEMENT.md).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from niyom.models import Circular, Relation

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS circulars (
    id            TEXT PRIMARY KEY,
    title         TEXT NOT NULL DEFAULT '',
    title_bn      TEXT NOT NULL DEFAULT '',
    title_en      TEXT NOT NULL DEFAULT '',
    number        TEXT NOT NULL DEFAULT '',
    date          TEXT NOT NULL DEFAULT '',
    department    TEXT NOT NULL DEFAULT '',
    doc_type      TEXT NOT NULL DEFAULT 'unknown',
    languages     TEXT NOT NULL DEFAULT '[]',
    source_url    TEXT NOT NULL DEFAULT '',
    pdf_url       TEXT NOT NULL DEFAULT '',
    content_hash  TEXT NOT NULL DEFAULT '',
    text          TEXT NOT NULL DEFAULT '',
    text_lang     TEXT NOT NULL DEFAULT 'bn',
    quality       REAL NOT NULL DEFAULT 0.0,
    quality_flags TEXT NOT NULL DEFAULT '[]',
    topics        TEXT NOT NULL DEFAULT '[]',
    fetched_at    TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS relations (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id         TEXT NOT NULL,
    relation          TEXT NOT NULL,
    target_ref        TEXT NOT NULL DEFAULT '',
    target_id         TEXT NOT NULL DEFAULT '',
    evidence          TEXT NOT NULL DEFAULT '[]',
    confidence        REAL NOT NULL DEFAULT 0.0,
    method            TEXT NOT NULL DEFAULT 'rule',
    affected_section  TEXT NOT NULL DEFAULT '',
    effective_date    TEXT NOT NULL DEFAULT '',
    created_at        TEXT NOT NULL DEFAULT '',
    UNIQUE(source_id, relation, target_ref, evidence)
);
CREATE INDEX IF NOT EXISTS idx_relations_source ON relations(source_id);
CREATE INDEX IF NOT EXISTS idx_relations_target ON relations(target_id);

CREATE TABLE IF NOT EXISTS topics (
    slug      TEXT PRIMARY KEY,
    name_en   TEXT NOT NULL DEFAULT '',
    name_bn   TEXT NOT NULL DEFAULT '',
    keywords  TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS circular_topics (
    circular_id TEXT NOT NULL,
    topic       TEXT NOT NULL,
    method      TEXT NOT NULL DEFAULT 'rule',
    confidence  REAL NOT NULL DEFAULT 0.0,
    PRIMARY KEY (circular_id, topic)
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);

CREATE VIRTUAL TABLE IF NOT EXISTS circulars_fts USING fts5(
    id UNINDEXED,
    title,
    text,
    content='circulars',
    content_rowid='rowid',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS circulars_ai AFTER INSERT ON circulars BEGIN
    INSERT INTO circulars_fts(rowid, id, title, text)
    VALUES (new.rowid, new.id, new.title, new.text);
END;

CREATE TRIGGER IF NOT EXISTS circulars_ad AFTER DELETE ON circulars BEGIN
    INSERT INTO circulars_fts(circulars_fts, rowid, id, title, text)
    VALUES ('delete', old.rowid, old.id, old.title, old.text);
END;

CREATE TRIGGER IF NOT EXISTS circulars_au AFTER UPDATE ON circulars BEGIN
    INSERT INTO circulars_fts(circulars_fts, rowid, id, title, text)
    VALUES ('delete', old.rowid, old.id, old.title, old.text);
    INSERT INTO circulars_fts(rowid, id, title, text)
    VALUES (new.rowid, new.id, new.title, new.text);
END;
"""


class Database:
    """Thin wrapper around sqlite3 with Niyom's schema."""

    def __init__(self, path: str | Path = ":memory:", readonly: bool = False) -> None:
        self.path = str(path)
        if readonly and self.path != ":memory:":
            uri = f"file:{self.path}?mode=ro"
            self.conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
        else:
            if self.path != ":memory:":
                Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        if not readonly:
            self.conn.executescript(SCHEMA)
            self._migrate()
        self._sync_fts()

    def _migrate(self) -> None:
        """Additive migrations for databases created by older versions."""
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(relations)")}
        if cols and "effective_date" not in cols:
            self.conn.execute(
                "ALTER TABLE relations ADD COLUMN effective_date TEXT NOT NULL DEFAULT ''"
            )
            self.conn.commit()

    # -- FTS maintenance for databases created before triggers existed --------
    def _sync_fts(self) -> None:
        try:
            self.conn.execute(
                "SELECT count(*) FROM sqlite_master WHERE name='circulars_fts'"
            ).fetchone()
            n = self.conn.execute(
                "SELECT count(*) FROM circulars_fts"
            ).fetchone()[0]
            rows = self.conn.execute("SELECT count(*) FROM circulars").fetchone()[0]
            if n != rows:
                self.conn.execute(
                    "INSERT INTO circulars_fts(circulars_fts) VALUES('rebuild')"
                )
        except sqlite3.OperationalError:
            pass

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- meta ----------------------------------------------------------------
    def set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.conn.commit()

    def get_meta(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    # -- circulars -----------------------------------------------------------
    def upsert_circular(self, c: Circular) -> None:
        self.conn.execute(
            """
            INSERT INTO circulars (id, title, title_bn, title_en, number, date, department,
                doc_type, languages, source_url, pdf_url, content_hash, text, text_lang,
                quality, quality_flags, topics, fetched_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title, title_bn=excluded.title_bn, title_en=excluded.title_en,
                number=excluded.number, date=excluded.date, department=excluded.department,
                doc_type=excluded.doc_type, languages=excluded.languages,
                source_url=excluded.source_url, pdf_url=excluded.pdf_url,
                content_hash=excluded.content_hash, text=excluded.text,
                text_lang=excluded.text_lang, quality=excluded.quality,
                quality_flags=excluded.quality_flags, topics=excluded.topics,
                fetched_at=excluded.fetched_at
            """,
            (
                c.id, c.title, c.title_bn, c.title_en, c.number, c.date, c.department,
                c.doc_type.value, json.dumps(c.languages, ensure_ascii=False),
                c.source_url, c.pdf_url, c.content_hash, c.text, c.text_lang,
                c.quality, json.dumps(c.quality_flags), json.dumps(c.topics,
                ensure_ascii=False), c.fetched_at,
            ),
        )
        self.conn.commit()

    def get_circular(self, circular_id: str) -> Circular | None:
        row = self.conn.execute(
            "SELECT * FROM circulars WHERE id=?", (circular_id,)
        ).fetchone()
        return self._row_to_circular(row) if row else None

    @staticmethod
    def _row_to_circular(row: sqlite3.Row) -> Circular:
        d = dict(row)
        for key in ("languages", "quality_flags", "topics"):
            try:
                d[key] = json.loads(d.get(key) or "[]")
            except (TypeError, ValueError):
                d[key] = []
        return Circular.from_dict(d)

    def all_circulars(self) -> Iterator[Circular]:
        for row in self.conn.execute("SELECT * FROM circulars ORDER BY date, id"):
            yield self._row_to_circular(row)

    def count_circulars(self) -> int:
        return int(self.conn.execute("SELECT count(*) FROM circulars").fetchone()[0])

    def circulars_as_of(self, as_of: str) -> list[Circular]:
        """Circulars issued on or before `as_of`."""
        return [
            self._row_to_circular(r)
            for r in self.conn.execute(
                "SELECT * FROM circulars WHERE date != '' AND date <= ? ORDER BY date",
                (as_of,),
            )
        ]

    def known_ids(self) -> set[str]:
        return {r["id"] for r in self.conn.execute("SELECT id FROM circulars")}

    # -- relations -----------------------------------------------------------
    def insert_relation(self, rel: Relation) -> None:
        self.conn.execute(
            """
            INSERT OR IGNORE INTO relations (source_id, relation, target_ref, target_id,
                evidence, confidence, method, affected_section, effective_date, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (
                rel.source_id, rel.relation.value, rel.target_ref, rel.target_id,
                json.dumps([e.to_dict() for e in rel.evidence], ensure_ascii=False),
                rel.confidence, rel.method.value, rel.affected_section,
                rel.effective_date, rel.created_at,
            ),
        )
        self.conn.commit()

    @staticmethod
    def _row_to_relation(row: sqlite3.Row) -> Relation:
        d = dict(row)
        d.pop("id", None)
        try:
            d["evidence"] = json.loads(d.get("evidence") or "[]")
        except (TypeError, ValueError):
            d["evidence"] = []
        return Relation.from_dict(d)

    def relations_from(self, circular_id: str) -> list[Relation]:
        rows = self.conn.execute(
            "SELECT * FROM relations WHERE source_id=? ORDER BY relation, target_ref",
            (circular_id,),
        )
        return [self._row_to_relation(r) for r in rows]

    def relations_to(self, circular_id: str) -> list[Relation]:
        rows = self.conn.execute(
            "SELECT * FROM relations WHERE target_id=? ORDER BY relation, source_id",
            (circular_id,),
        )
        return [self._row_to_relation(r) for r in rows]

    def all_relations(self) -> list[Relation]:
        rows = self.conn.execute("SELECT * FROM relations ORDER BY source_id, id")
        return [self._row_to_relation(r) for r in rows]

    def count_relations(self, method: str | None = None) -> int:
        if method:
            return int(
                self.conn.execute(
                    "SELECT count(*) FROM relations WHERE method=?", (method,)
                ).fetchone()[0]
            )
        return int(self.conn.execute("SELECT count(*) FROM relations").fetchone()[0])

    # -- topics --------------------------------------------------------------
    def set_topics_catalog(self, topics: Iterable[Any]) -> None:
        self.conn.executemany(
            "INSERT OR REPLACE INTO topics (slug, name_en, name_bn, keywords) VALUES (?,?,?,?)",
            [
                (t.slug, t.name_en, t.name_bn, json.dumps(t.keywords, ensure_ascii=False))
                for t in topics
            ],
        )
        self.conn.commit()

    def add_topic_tag(
        self, circular_id: str, topic: str, method: str = "rule", confidence: float = 1.0
    ) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO circular_topics (circular_id, topic, method, confidence)
            VALUES (?,?,?,?)
            """,
            (circular_id, topic, method, confidence),
        )
        self.conn.commit()

    def topics_for(self, circular_id: str) -> list[str]:
        return [
            r["topic"]
            for r in self.conn.execute(
                "SELECT topic FROM circular_topics WHERE circular_id=? ORDER BY topic",
                (circular_id,),
            )
        ]

    def circulars_for_topic(self, topic: str, as_of: str = "") -> list[Circular]:
        sql = (
            "SELECT c.* FROM circulars c JOIN circular_topics t ON t.circular_id=c.id "
            "WHERE t.topic=?"
        )
        args: list[Any] = [topic]
        if as_of:
            sql += " AND c.date != '' AND c.date <= ?"
            args.append(as_of)
        sql += " ORDER BY c.date DESC, c.id"
        return [self._row_to_circular(r) for r in self.conn.execute(sql, args)]

    def topic_catalog(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM topics ORDER BY slug")]

    # -- search (BM25 over FTS5) --------------------------------------------
    def search(
        self,
        query: str,
        as_of: str = "",
        limit: int = 20,
        department: str = "",
        topic: str = "",
    ) -> list[dict[str, Any]]:
        """BM25 search. `as_of` restricts to circulars issued on/before that date.

        The query is passed to FTS5 as a user query; unbalanced quotes are
        stripped so arbitrary user input cannot raise a syntax error.
        """
        fts_query = _sanitize_fts_query(query)
        if not fts_query:
            return []
        sql = [
            "SELECT c.id, c.title, c.title_bn, c.title_en, c.date, c.department, "
            "c.doc_type, c.source_url, c.pdf_url, c.quality, "
            "bm25(circulars_fts) AS rank, snippet(circulars_fts, 2, '<mark>', '</mark>', '…', 18) AS snip "
            "FROM circulars_fts JOIN circulars c ON c.id = circulars_fts.id "
            "WHERE circulars_fts MATCH ?"
        ]
        args: list[Any] = [fts_query]
        if as_of:
            sql.append("AND c.date != '' AND c.date <= ?")
            args.append(as_of)
        if department:
            sql.append("AND c.department = ?")
            args.append(department.upper())
        if topic:
            sql.append(
                "AND c.id IN (SELECT circular_id FROM circular_topics WHERE topic=?)"
            )
            args.append(topic)
        sql.append("ORDER BY rank LIMIT ?")
        args.append(limit)
        rows = self.conn.execute(" ".join(sql), args).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = {k: r[k] for k in r.keys() if k != "rank"}  # noqa: SIM118
            d["rank"] = float(r["rank"])
            out.append(d)
        return out


def _sanitize_fts_query(query: str) -> str:
    """Turn free text into a safe FTS5 query: quote terms, AND them together."""
    tokens = query.replace('"', " ").split()
    if not tokens:
        return ""
    parts = []
    for t in tokens:
        cleaned = "".join(ch for ch in t if ch.isalnum() or ch in "_぀-ヿ一-鿿")
        if cleaned:
            parts.append(f'"{cleaned}"')
    return " AND ".join(parts)


def open_db(path: str | Path | None = None, readonly: bool = False) -> Database:
    from niyom.config import DB_PATH

    return Database(path or DB_PATH, readonly=readonly)
