"""Shared fixtures for Niyom tests."""

from __future__ import annotations

import pytest

from niyom.models import Circular, DocType, Evidence, Relation, RelationType
from niyom.storage.db import Database


@pytest.fixture
def db():
    d = Database(":memory:")
    yield d
    d.close()


@pytest.fixture
def tmp_db_path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def sample_circular():
    return Circular(
        id="c-brpd-12-2025",
        title="Loan rescheduling guidelines",
        title_bn="ঋণ পুনঃনির্ধারণ নির্দেশনা",
        title_en="Loan rescheduling guidelines",
        number="12/2025",
        date="2025-06-15",
        department="BRPD",
        doc_type=DocType.CIRCULAR,
        languages=["bn", "en"],
        source_url="https://example.com/c1",
        pdf_url="https://example.com/c1.pdf",
        text="Loan rescheduling ceiling extended. Banks shall comply.",
        text_lang="bn",
        quality=0.9,
        topics=["loan"],
    )


@pytest.fixture
def sample_circular2():
    return Circular(
        id="c-brpd-04-2023",
        title="Original circular",
        number="04/2023",
        date="2023-03-10",
        department="BRPD",
        doc_type=DocType.CIRCULAR,
        text="Original provisions.",
        topics=["loan"],
    )


@pytest.fixture
def populated_db(db, sample_circular, sample_circular2):
    db.upsert_circular(sample_circular)
    db.upsert_circular(sample_circular2)
    db.add_topic_tag(sample_circular.id, "loan", method="rule", confidence=1.0)
    db.add_topic_tag(sample_circular2.id, "loan", method="rule", confidence=1.0)
    db.set_topics_catalog([])
    rel = Relation(
        source_id=sample_circular.id,
        relation=RelationType.AMENDS,
        target_ref="Circular No. 04/2023",
        target_id=sample_circular2.id,
        evidence=[Evidence(start=0, end=10, quote="amended")],
        confidence=0.9,
        method=__import__("niyom.models", fromlist=["Method"]).Method.RULE,
        effective_date="2025-06-15",
        created_at="2025-06-16",
    )
    db.insert_relation(rel)
    db.set_meta("last_pipeline_run", "2025-06-20")
    return db


def pytest_sessionstart(session):
    import os
    pdfs = ["unicode_bangla.pdf", "english.pdf", "scanned.pdf", "bijoy_like.pdf"]
    d = os.path.join(os.path.dirname(__file__), "fixtures", "pdf")
    if any(not os.path.exists(os.path.join(d, p)) for p in pdfs):
        import runpy
        runpy.run_path(os.path.join(os.path.dirname(__file__), "make_fixtures.py"), run_name="__main__")
