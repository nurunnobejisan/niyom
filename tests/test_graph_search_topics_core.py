from __future__ import annotations

from niyom.graph.builder import Graph, now_iso, relation_is_on
from niyom.models import Circular, Evidence, Relation, RelationType, Status
from niyom.search.engine import Searcher, SearchHit, _to_hit
from niyom.topics.taxonomy import TagResult, catalog, get_topic, tag_circular, tag_text


def test_graph_build_and_status(populated_db):
    g = Graph.build(list(populated_db.all_circulars()), populated_db.all_relations())
    assert g.circulars
    sv = g.status_as_of("c-brpd-12-2025", "2025-06-30")
    assert sv.status in (Status.AMENDED, Status.IN_FORCE, Status.SUPERSEDED, Status.REPEALED)
    assert sv.circular_id == "c-brpd-12-2025"


def test_graph_chain(populated_db):
    g = Graph.build(list(populated_db.all_circulars()), populated_db.all_relations())
    chain = g.chain("c-brpd-12-2025")
    assert isinstance(chain, list)
    assert "c-brpd-12-2025" in chain


def test_graph_edges(populated_db):
    g = Graph.build(list(populated_db.all_circulars()), populated_db.all_relations())
    assert isinstance(g.edges_from("c-brpd-12-2025"), list)
    assert isinstance(g.edges_to("c-brpd-04-2023"), list)


def test_graph_require_evidence_drops():
    c1 = Circular(id="a", date="2025-01-01")
    c2 = Circular(id="b", date="2023-01-01")
    rel = Relation(source_id="a", relation=RelationType.AMENDS, target_ref="b", target_id="b", evidence=[])
    g = Graph.build([c1, c2], [rel], require_evidence=True)
    assert g.edges_from("a") == []
    g2 = Graph.build([c1, c2], [rel], require_evidence=False)
    assert len(g2.edges_from("a")) == 1


def test_graph_unknown_circular():
    g = Graph.build([], [])
    sv = g.status_as_of("nope", "2025-01-01")
    assert sv.status == Status.IN_FORCE
    assert g.chain("nope") == []


def test_relation_is_on():
    assert relation_is_on("2025-06-15", "2025-01-01") is True
    assert relation_is_on("2025-06-15", "2026-01-01") is False
    assert relation_is_on("2025-06-15", None) is True


def test_now_iso():
    assert isinstance(now_iso(), str)


def test_topics_catalog():
    cats = catalog()
    assert isinstance(cats, list)
    assert len(cats) > 0


def test_get_topic():
    t = get_topic(catalog()[0].slug)
    assert t is not None
    assert get_topic("nope-xyz") is None


def test_tag_text():
    tr = tag_text("loan rescheduling guidelines")
    assert isinstance(tr, TagResult)
    assert hasattr(tr, "topics")


def test_tag_circular(populated_db):
    c = populated_db.get_circular("c-brpd-12-2025")
    tr = tag_circular(c)
    assert isinstance(tr, TagResult)


def test_searcher(populated_db):
    s = Searcher(populated_db)
    hits = s.search("loan", limit=5)
    assert isinstance(hits, list)
    # as_of
    s.search("loan", as_of="2025-12-31")
    s.search("loan", department="BRPD")
    s.search("loan", topic="loan")
    # empty
    assert s.search("") == []


def test_search_hit_to_hit():
    row = {"id": "x", "title": "t", "title_bn": "tb", "title_en": "te",
           "date": "2025-01-01", "department": "BRPD", "doc_type": "circular",
           "source_url": "u", "pdf_url": "p", "quality": 0.9, "rank": -1.0,
           "snip": "snippet"}
    hit = _to_hit(row)
    assert isinstance(hit, SearchHit)
    assert hit.id == "x"


def test_core_niyom(populated_db, tmp_path):
    from niyom.core import Niyom
    # load from in-memory path not possible via file; create via Database
    n = Niyom(populated_db)
    assert n.search("loan") is not None
    assert n.get("c-brpd-12-2025") is not None
    assert n.relations("c-brpd-12-2025") is not None
    sv = n.status_as_of("c-brpd-12-2025", "2025-06-30")
    assert sv is not None
    assert n.chain("c-brpd-12-2025") is not None
    assert n.as_of("2025-12-31") is not None
    assert n.whats_new("2024-01-01") is not None
    assert n.topics() is not None
    assert n.by_topic("loan") is not None
    assert n.stats()["circulars"] == 2
    # export
    out = tmp_path / "out"
    n.export(out, formats=("jsonl",))
    assert out.exists()


def test_core_load_missing(tmp_path):
    import pytest

    from niyom.core import Niyom
    with pytest.raises(FileNotFoundError):
        Niyom.load(tmp_path / "nope.db")


def test_core_create(tmp_path):
    from niyom.core import Niyom
    p = tmp_path / "new.db"
    n = Niyom.create(p)
    assert n is not None
    n.close()


def test_graph_status_not_issued():
    from niyom.graph.builder import Graph
    from niyom.models import Circular
    c = Circular(id="a", date="2025-06-01")
    g = Graph.build([c], [])
    sv = g.status_as_of("a", "2025-01-01")
    assert "not yet issued" in sv.reason


def test_graph_superseded():
    from niyom.graph.builder import Graph
    from niyom.models import Circular, Method, Relation, RelationType, Status
    c1 = Circular(id="a", date="2023-01-01")
    c2 = Circular(id="b", date="2025-01-01")
    rel = Relation(source_id="b", relation=RelationType.SUPERSEDES, target_ref="a",
                  target_id="a", evidence=[Evidence(0, 1, "q")], method=Method.RULE,
                  effective_date="2025-01-01")
    g = Graph.build([c1, c2], [rel])
    sv = g.status_as_of("a", "2025-06-01")
    assert sv.status == Status.SUPERSEDED
    assert sv.superseded_by == "b"


def test_graph_chain_walk():
    from niyom.graph.builder import Graph
    from niyom.models import Circular, Method, Relation, RelationType
    c1 = Circular(id="a", date="2023-01-01")
    c2 = Circular(id="b", date="2025-01-01")
    rel = Relation(source_id="b", relation=RelationType.SUPERSEDES, target_ref="a",
                  target_id="a", evidence=[Evidence(0, 1, "q")], method=Method.RULE,
                  effective_date="2025-01-01")
    g = Graph.build([c1, c2], [rel])
    chain = g.chain("a")
    assert "a" in chain
    assert "b" in chain


def test_searcher_hybrid(populated_db):
    from niyom.search.engine import Searcher

    class FakeEmbedder:
        def encode(self, texts, normalize_embeddings=True):
            return [[0.1, 0.2] for _ in texts]

    s = Searcher(populated_db, hybrid=True)
    s._embedder = FakeEmbedder()
    hits = s.search("loan", limit=5)
    assert isinstance(hits, list)
    s.search("loan", as_of="2025-12-31", department="BRPD", topic="loan")
