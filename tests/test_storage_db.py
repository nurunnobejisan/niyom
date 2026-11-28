from __future__ import annotations

from niyom.models import Circular, DocType, Evidence, Method, Relation, RelationType
from niyom.storage.db import Database, _sanitize_fts_query, open_db


def test_db_basic(db):
    assert db.count_circulars() == 0
    c = Circular(id="c1", title="t", date="2025-01-01", department="BRPD", text="hello world")
    db.upsert_circular(c)
    assert db.count_circulars() == 1
    assert db.get_circular("c1").id == "c1"
    assert list(db.all_circulars())
    assert db.known_ids() == {"c1"}


def test_db_circulars_as_of(db):
    c = Circular(id="c1", title="t", date="2025-01-01")
    db.upsert_circular(c)
    assert len(db.circulars_as_of("2025-12-31")) == 1
    assert len(db.circulars_as_of("2024-01-01")) == 0


def test_db_relations(db):
    c1 = Circular(id="c1", title="t", date="2025-01-01")
    c2 = Circular(id="c2", title="t2", date="2023-01-01")
    db.upsert_circular(c1)
    db.upsert_circular(c2)
    rel = Relation(source_id="c1", relation=RelationType.AMENDS, target_ref="c2",
                  target_id="c2", evidence=[Evidence(0, 5, "q")], method=Method.RULE)
    db.insert_relation(rel)
    assert db.count_relations() == 1
    assert db.count_relations("rule") == 1
    assert db.relations_from("c1")
    assert db.relations_to("c2")
    assert db.all_relations()


def test_db_topics(db):
    c = Circular(id="c1", title="t", date="2025-01-01")
    db.upsert_circular(c)
    from niyom.topics.taxonomy import Topic  # noqa
    # set topics catalog with a simple object
    from types import SimpleNamespace
    T = SimpleNamespace(slug="loan", name_en="Loan", name_bn="ঋণ", keywords=["loan"])
    db.set_topics_catalog([T])
    db.add_topic_tag("c1", "loan", method="rule", confidence=1.0)
    assert db.topics_for("c1") == ["loan"]
    assert db.circulars_for_topic("loan")
    assert db.topic_catalog()


def test_db_meta(db):
    db.set_meta("k", "v")
    assert db.get_meta("k") == "v"
    assert db.get_meta("nope", "d") == "d"


def test_db_search(db):
    c = Circular(id="c1", title="loan rescheduling", date="2025-01-01", text="loan rescheduling ceiling")
    db.upsert_circular(c)
    rows = db.search("loan")
    assert isinstance(rows, list)
    # as_of filter
    db.search("loan", as_of="2025-12-31")
    db.search("loan", department="BRPD")
    db.search("loan", topic="loan")
    # empty query
    assert db.search("") == []
    # sanitize
    assert _sanitize_fts_query('a"b') == '"a" AND "b"'


def test_db_context_manager(tmp_path):
    p = tmp_path / "t.db"
    with Database(p) as d:
        d.set_meta("x", "y")
    d2 = Database(p, readonly=True)
    assert d2.get_meta("x") == "y"
    d2.close()


def test_open_db(tmp_path):
    p = tmp_path / "t2.db"
    d = open_db(p)
    assert d is not None
    d.close()


def test_db_migrate(tmp_path):
    # create db without effective_date column? Hard; just ensure _migrate runs
    p = tmp_path / "m.db"
    d = Database(p)
    d.close()
    d2 = Database(p)
    d2.close()


def test_row_to_circular_roundtrip(db):
    c = Circular(id="c1", title="t", date="2025-01-01", doc_type=DocType.CIRCULAR,
                languages=["bn"], quality_flags=["f"], topics=["x"])
    db.upsert_circular(c)
    c2 = db.get_circular("c1")
    assert c2.doc_type == DocType.CIRCULAR
    assert c2.languages == ["bn"]
    assert c2.topics == ["x"]
