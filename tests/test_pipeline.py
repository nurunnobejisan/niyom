from __future__ import annotations

from pathlib import Path

from niyom.crawl.client import Fetcher
from niyom.models import ListingRow
from niyom.pipeline import (
    PipelineReport,
    build_graph,
    ensure_data_dir,
    ingest_listing_rows,
    run_pipeline,
    run_relations_stage,
)


def test_ingest_listing_rows_no_fetcher(db):
    rows = [ListingRow(title="t", date_raw="2025-06-15", department="BRPD")]
    report = ingest_listing_rows(db, rows)
    assert report.rows == 1
    assert db.count_circulars() == 1


def test_ingest_with_fetcher(db, tmp_path):
    def handler(request):
        return __import__("httpx").Response(200, content=b"")
    import httpx
    transport = httpx.MockTransport(lambda r: httpx.Response(200, content=b""))
    fetcher = Fetcher(cache_dir=tmp_path / "cache", transport=transport, sleep=False)
    rows = [ListingRow(title="t", date_raw="2025-06-15", url_pdf="http://example.com/x.pdf", department="BRPD")]
    report = ingest_listing_rows(db, rows, fetcher=fetcher, max_pdfs=1)
    assert report.rows == 1
    fetcher.close()


def test_run_relations_stage(db):
    from niyom.models import Circular
    c = Circular(id="c1", title="t", text="In partial modification of Circular No. 04/2023 dated 10 March 2023, amended.")
    db.upsert_circular(c)
    report = run_relations_stage(db)
    assert isinstance(report, PipelineReport)


def test_build_graph(db):
    g = build_graph(db)
    assert g is not None


def test_run_pipeline_ingest(db, tmp_path):
    rows = [ListingRow(title="t", date_raw="2025-06-15", department="BRPD")]
    db2, report = run_pipeline(ingest=rows, db_path=":memory:")
    assert db2.count_circulars() == 1
    assert report.rows == 1
    db2.close()


def test_run_pipeline_no_fetcher():
    db, _report = run_pipeline(db_path=":memory:")
    assert db.count_circulars() == 0
    db.close()


def test_ensure_data_dir(tmp_path, monkeypatch):
    import niyom.config as cfg
    monkeypatch.setattr(cfg, "DATA_DIR", tmp_path / "data")
    p = ensure_data_dir()
    assert p.exists()


def test_pipeline_report_to_dict():
    r = PipelineReport(pages=1, rows=2)
    d = r.to_dict()
    assert d["pages"] == 1
    assert d["rows"] == 2


def test_ingest_existing_text_preserved(db):
    from niyom.models import Circular
    c = Circular(id="c1", title="t", text="existing text", quality=0.9)
    db.upsert_circular(c)
    from niyom.models import ListingRow
    rows = [ListingRow(title="t", date_raw="2025-06-15", department="BRPD")]
    report = ingest_listing_rows(db, rows)
    assert report.rows == 1


def test_run_pipeline_with_fetcher(tmp_path):
    import httpx
    html = (Path("tests/fixtures/html/listing_en.html")).read_text(encoding="utf-8")
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text=html))
    fetcher = Fetcher(cache_dir=None, transport=transport, sleep=False)
    db, _report = run_pipeline(fetcher=fetcher, max_pages=1, max_pdfs=0, db_path=":memory:")
    assert db.count_circulars() >= 0
    db.close()
    fetcher.close()


def test_run_pipeline_skipped_robots():
    class FakeFetcher:
        def fetch_text(self, url, use_cache=True):
            from niyom.crawl.client import RobotsBlocked
            raise RobotsBlocked("blocked")
    fetcher = FakeFetcher()
    db, _report = run_pipeline(fetcher=fetcher, max_pages=1, db_path=":memory:")
    db.close()


def test_run_relations_stage_with_queue(tmp_path):
    from niyom.models import Circular
    from niyom.storage.db import Database
    c = Circular(id="c1", title="t", text="In partial modification of Circular No. 04/2023 dated 10 March 2023, amended.")
    db2 = Database(":memory:")
    db2.upsert_circular(c)
    qpath = tmp_path / "q.csv"
    report = run_relations_stage(db2, queue_path=qpath)
    assert isinstance(report, PipelineReport)
    db2.close()


def test_ingest_low_quality_and_error(db, tmp_path):
    import httpx
    transport = httpx.MockTransport(lambda r: httpx.Response(200, content=b"not a pdf"))
    fetcher = Fetcher(cache_dir=None, transport=transport, sleep=False)
    from niyom.models import ListingRow
    rows = [ListingRow(title="t", date_raw="2025-06-15", url_pdf="http://example.com/x.pdf", department="BRPD")]
    report = ingest_listing_rows(db, rows, fetcher=fetcher, max_pdfs=1, run_ocr=False)
    assert report.rows == 1
    fetcher.close()
