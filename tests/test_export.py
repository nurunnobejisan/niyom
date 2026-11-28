from __future__ import annotations

from types import SimpleNamespace

from niyom.storage.export import export_all, export_graphml, export_jsonl, export_parquet


def _db_with_topic(db):
    t = SimpleNamespace(slug="loan", name_en="Loan", name_bn="ঋণ", keywords=["loan"])
    db.set_topics_catalog([t])
    return db


def test_export_jsonl(populated_db, tmp_path):
    _db_with_topic(populated_db)
    out = tmp_path / "out"
    paths = export_jsonl(populated_db, out)
    assert "circulars" in paths
    assert paths["circulars"].exists()
    assert paths["relations"].exists()
    assert paths["topics"].exists()


def test_export_graphml(populated_db, tmp_path):
    out = tmp_path / "out" / "g.graphml"
    p = export_graphml(populated_db, out)
    assert p.exists()
    content = p.read_text()
    assert "graphml" in content


def test_export_all(populated_db, tmp_path):
    out = tmp_path / "out"
    result = export_all(populated_db, out, formats=("jsonl", "graphml", "parquet"))
    assert "circulars" in result
    assert "graphml" in result


def test_export_parquet(populated_db, tmp_path):
    out = tmp_path / "out"
    try:
        paths = export_parquet(populated_db, out)
        assert isinstance(paths, dict)
    except RuntimeError:
        pass


def test_export_graphml_no_target(populated_db, tmp_path):
    from niyom.models import Evidence, Method, Relation, RelationType
    rel = Relation(source_id="c-brpd-12-2025", relation=RelationType.REFERS_TO,
                  target_ref="x", target_id="", evidence=[Evidence(0, 1, "q")],
                  method=Method.RULE)
    populated_db.insert_relation(rel)
    out = tmp_path / "out" / "g2.graphml"
    p = export_graphml(populated_db, out)
    assert p.exists()
