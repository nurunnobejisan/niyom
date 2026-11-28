"""End-to-end pipeline: crawl → extract → metadata → relations → graph → index.

    niyom update            # incremental crawl + ingest + relations
    Niyom.update_pipeline() # same, programmatically

Everything is deterministic and offline-testable: given a Fetcher backed by
fixtures, `run_pipeline` produces the same niyom.db every time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from niyom.config import DATA_DIR, DB_PATH
from niyom.crawl.client import Fetcher
from niyom.crawl.crawler import CrawlState, crawl_listings, fetch_pdf
from niyom.extract.text import extract_document
from niyom.graph.builder import Graph
from niyom.metadata.parser import parse_listing_row
from niyom.models import ListingRow
from niyom.relations.pipeline import run_relations
from niyom.storage.db import Database
from niyom.topics.taxonomy import tag_circular


@dataclass
class PipelineReport:
    pages: int = 0
    rows: int = 0
    new_circulars: int = 0
    texts_extracted: int = 0
    low_quality: int = 0
    relations_accepted: int = 0
    relations_review: int = 0
    llm_calls: int = 0
    topics_tagged: int = 0
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return dict(self.__dict__)


def ingest_listing_rows(
    db: Database,
    rows: list[ListingRow],
    fetcher: Fetcher | None = None,
    max_pdfs: int = 10_000,
    run_ocr: bool = True,
    report: PipelineReport | None = None,
) -> PipelineReport:
    """Parse rows → extract text (when a PDF is reachable) → upsert into DB."""
    report = report or PipelineReport()
    fetched = 0
    for row in rows:
        text = ""
        if row.url_pdf and fetcher is not None and fetched < max_pdfs:
            try:
                pdf_bytes = fetch_pdf(fetcher, row.url_pdf)
                doc = extract_document(pdf_bytes, run_ocr=run_ocr)
                text = doc.text
                report.texts_extracted += 1
                if doc.quality < 0.5:
                    report.low_quality += 1
                fetched += 1
            except Exception as exc:
                report.errors.append(f"extract {row.url_pdf}: {exc}")
        circular = parse_listing_row(row, text=text)
        existing = db.get_circular(circular.id)
        if existing is None:
            report.new_circulars += 1
        elif existing.text and not text:
            # keep previously extracted text when the re-parse has none
            circular.text = existing.text
            circular.quality = existing.quality
            circular.quality_flags = existing.quality_flags
            circular.content_hash = existing.content_hash
        if fetcher is not None and row.url_pdf:
            try:
                import hashlib

                circular.content_hash = hashlib.sha256(
                    fetcher.cache_lookup(row.url_pdf) or b""
                ).hexdigest()
            except Exception:
                pass
        circular.fetched_at = datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        db.upsert_circular(circular)
        report.rows += 1
    return report


def run_relations_stage(
    db: Database, llm=None, use_llm: bool = False, queue_path: Path | None = None
) -> PipelineReport:
    """Relations + topic tagging over everything currently in the DB."""
    report = PipelineReport()
    circulars = list(db.all_circulars())
    result = run_relations(circulars, llm=llm, use_llm=use_llm, queue_path=queue_path)
    for rel in result.accepted:
        db.insert_relation(rel)
    report.relations_accepted = len(result.accepted)
    report.relations_review = len(result.needs_review)
    report.llm_calls = result.llm_calls

    for c in circulars:
        tags = tag_circular(c)
        for slug in tags.topics:
            db.add_topic_tag(c.id, slug, method="rule", confidence=0.8)
            report.topics_tagged += 1
    return report


def build_graph(db: Database) -> Graph:
    return Graph.build(list(db.all_circulars()), db.all_relations())


def run_pipeline(
    fetcher: Fetcher | None = None,
    pages: list[str] | None = None,
    db_path: str | Path | None = None,
    state: CrawlState | None = None,
    max_pages: int = 20,
    max_pdfs: int = 10_000,
    use_llm: bool = False,
    llm=None,
    run_ocr: bool = True,
    ingest: list[ListingRow] | None = None,
) -> tuple[Database, PipelineReport]:
    """One full pass. `ingest=` bypasses crawling (fixtures / demo data)."""
    db = Database(db_path or DB_PATH)
    report = PipelineReport()

    if ingest is not None:
        rows = ingest
    elif fetcher is not None:
        crawl = crawl_listings(fetcher, pages=pages, state=state, max_pages=max_pages)
        report.pages = crawl.pages_visited
        rows = crawl.rows
        report.errors.extend(crawl.errors)
        if crawl.skipped_robots:
            report.errors.append("crawl stopped: robots.txt disallows access")
    else:
        rows = []

    if rows:
        ingest_listing_rows(
            db, rows, fetcher=fetcher, max_pdfs=max_pdfs, run_ocr=run_ocr,
            report=report,
        )
    rel_report = run_relations_stage(db, llm=llm, use_llm=use_llm)
    report.relations_accepted = rel_report.relations_accepted
    report.relations_review = rel_report.relations_review
    report.llm_calls = rel_report.llm_calls
    report.topics_tagged = rel_report.topics_tagged

    db.set_meta("last_pipeline_run", datetime.now(timezone.utc).isoformat())
    return db, report


def ensure_data_dir() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR
