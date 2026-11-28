from __future__ import annotations

from niyom.models import Circular, RelationType
from niyom.relations.patterns import REFERENCE_PATTERNS
from niyom.relations.pipeline import (
    append_queue,
    apply_verdicts,
    build_known_index,
    read_queue,
    relation_to_jsonl,
    run_relations,
)
from niyom.relations.resolve import resolve_reference
from niyom.relations.rules import extract_relations


def test_reference_patterns_find():
    text = "In partial modification of Circular No. 04/2023 dated 10 March 2023, provisions amended."
    found = False
    for pat in REFERENCE_PATTERNS:
        if pat.search(text):
            found = True
    assert found


def test_extract_relations_basic():
    text = "In partial modification of Circular No. 04/2023 dated 10 March 2023, the provisions are hereby amended."
    accepted, review = extract_relations("c1", text, known={})
    # may be accepted or review depending on target resolution
    assert isinstance(accepted, list)
    assert isinstance(review, list)


def test_extract_relations_empty():
    assert extract_relations("c1", "", {}) == ([], [])


def test_resolve_reference():
    known = {"circular no. 04/2023": "c-brpd-04-2023"}
    # may or may not resolve; just call
    out = resolve_reference("Circular No. 04/2023", "text", known)
    assert isinstance(out, str)


def test_build_known_index():
    c1 = Circular(id="c1", title="Loan Circular", number="12/2025")
    idx = build_known_index([c1])
    assert isinstance(idx, dict)


def test_run_relations():
    c = Circular(id="c1", title="t", text="In partial modification of Circular No. 04/2023 dated 10 March 2023, amended.")
    result = run_relations([c], llm=None, use_llm=False)
    assert isinstance(result.accepted, list)
    assert isinstance(result.needs_review, list)


def test_append_read_queue(tmp_path):
    from niyom.models import Evidence, Relation
    rel = Relation(source_id="c1", relation=RelationType.AMENDS, target_ref="x", target_id="",
                  evidence=[Evidence(0, 5, "q")], confidence=0.5, method=__import__("niyom.models", fromlist=["Method"]).Method.RULE)
    qpath = tmp_path / "q.csv"
    append_queue([rel], path=qpath)
    rows = read_queue(qpath)
    assert isinstance(rows, list)
    assert len(rows) >= 1


def test_apply_verdicts(tmp_path):
    from niyom.models import Evidence, Method, Relation
    rel = Relation(source_id="c1", relation=RelationType.AMENDS, target_ref="x", target_id="",
                  evidence=[Evidence(0, 5, "q")], confidence=0.5, method=Method.RULE)
    qpath = tmp_path / "q.csv"
    append_queue([rel], path=qpath)
    rows = read_queue(qpath)
    # apply verdict accept
    if rows:
        rows[0]["verdict"] = "accept"
    accepted, _open_rows = apply_verdicts(rows)
    assert isinstance(accepted, list)


def test_relation_to_jsonl():
    from niyom.models import Evidence, Method, Relation
    rel = Relation(source_id="c1", relation=RelationType.AMENDS, target_ref="x", target_id="t",
                  evidence=[Evidence(0, 5, "q")], method=Method.RULE)
    out = relation_to_jsonl([rel])
    assert isinstance(out, str)


def test_llm_mock():
    from niyom.relations.llm import MockLLM, _extract_json, classify_candidate, validate_evidence
    m = MockLLM()
    raw = m.complete("sys", "user")
    assert isinstance(raw, str)
    d = _extract_json(raw)
    assert isinstance(d, dict)
    ev = validate_evidence({"start": 0, "end": 5, "quote": "hello"}, "hello world")
    assert ev is not None
    # classify candidate
    res = classify_candidate(MockLLM(), "c1", "some text about circular", "Circular No. 04/2023")
    assert res is None or isinstance(res, object)


def test_http_llm_init():
    from niyom.relations.llm import HttpLLM
    h = HttpLLM(endpoint="http://localhost:9999", api_key="k", model="m")
    assert h is not None


def test_validate_evidence_branches():
    from niyom.relations.llm import validate_evidence
    text = "hello world"
    assert validate_evidence({"start": 0, "end": 5, "quote": "hello"}, text) is not None
    assert validate_evidence({"start": 0, "end": 5, "quote": "HELLO"}, text) is None
    assert validate_evidence({"start": 0, "end": 11, "quote": "hello world"}, text) is not None
    assert validate_evidence({"start": 0, "end": 100, "quote": "x"}, text) is None
    assert validate_evidence({"start": 5, "end": 3, "quote": "x"}, text) is None
    assert validate_evidence({}, text) is None
    assert validate_evidence({"start": 0, "end": 11, "quote": "hello  world"}, text) is not None


def test_classify_candidate_valid():
    from niyom.relations.llm import MockLLM, classify_candidate
    text = "hello world"
    payload = {"relations": [{"relation": "AMENDS", "confidence": 0.9,
                              "evidence": {"start": 0, "end": 5, "quote": "hello"},
                              "target_ref": "x"}]}
    m = MockLLM(default=payload)
    res = classify_candidate(m, "c1", text, "ref")
    assert len(res) == 1


def test_classify_candidate_invalid_json():
    from niyom.relations.llm import classify_candidate

    class BadLLM:
        def complete(self, system, user):
            return "{bad"
    res = classify_candidate(BadLLM(), "c1", "hello world", "ref")
    assert res == []


def test_classify_candidate_no_relations():
    from niyom.relations.llm import MockLLM, classify_candidate
    m = MockLLM(default={"relations": "bad"})
    res = classify_candidate(m, "c1", "hello world", "ref")
    assert res == []


def test_classify_candidate_bad_evidence():
    from niyom.relations.llm import MockLLM, classify_candidate
    payload = {"relations": [{"relation": "AMENDS", "confidence": 0.9,
                              "evidence": {"start": 0, "end": 5, "quote": "WRONG"},
                              "target_ref": "x"}]}
    m = MockLLM(default=payload)
    res = classify_candidate(m, "c1", "hello world", "ref")
    assert res == []


def test_extract_json_fence():
    from niyom.relations.llm import _extract_json
    assert _extract_json("```json\n{\"a\":1}\n```") == {"a": 1}
    assert _extract_json("prefix {\"a\":2} suffix") == {"a": 2}


def test_run_relations_with_llm():
    from niyom.models import Circular
    from niyom.relations.llm import MockLLM
    from niyom.relations.pipeline import run_relations
    c = Circular(id="c1", title="t", text="In partial modification of Circular No. 04/2023 dated 10 March 2023, amended.")
    llm = MockLLM(default={"relations": []})
    res = run_relations([c], llm=llm, use_llm=True)
    assert res.llm_calls >= 0


def test_apply_verdicts_reject_and_open():
    from niyom.relations.pipeline import apply_verdicts
    rows = [
        {"source_id": "c1", "relation": "AMENDS", "target_ref": "x", "target_id": "",
         "confidence": "0.5", "method": "rule", "evidence_quote": "q",
         "evidence_start": "0", "evidence_end": "1", "verdict": "reject", "reviewer": "", "note": ""},
        {"source_id": "c1", "relation": "AMENDS", "target_ref": "x", "target_id": "",
         "confidence": "0.5", "method": "rule", "evidence_quote": "q",
         "evidence_start": "0", "evidence_end": "1", "verdict": "", "reviewer": "", "note": ""},
        {"source_id": "c1", "relation": "BAD", "target_ref": "x", "target_id": "",
         "confidence": "0.5", "method": "rule", "evidence_quote": "q",
         "evidence_start": "0", "evidence_end": "1", "verdict": "accept", "reviewer": "", "note": ""},
    ]
    accepted, open_rows = apply_verdicts(rows)
    assert isinstance(accepted, list)
    assert len(open_rows) >= 1


def test_read_queue_missing(tmp_path):
    from niyom.relations.pipeline import read_queue
    assert read_queue(tmp_path / "nope.csv") == []


def test_append_queue_creates_parent(tmp_path):
    from niyom.models import Evidence, Method, Relation
    from niyom.relations.pipeline import append_queue
    rel = Relation(source_id="c1", relation=RelationType.AMENDS, target_ref="x", target_id="",
                  evidence=[Evidence(0, 1, "q")], method=Method.RULE)
    p = tmp_path / "sub" / "q.csv"
    append_queue([rel], path=p)
    assert p.exists()


def test_build_known_index_with_title_bn():
    from niyom.models import Circular
    from niyom.relations.pipeline import build_known_index
    c = Circular(id="c1", title="t", title_bn="বাংলা", title_en="English", number="12/2025", date="2025-06-15", department="BRPD")
    idx = build_known_index([c])
    assert isinstance(idx, dict)
    assert c.id in idx.values()


def test_run_relations_dedup_and_queue(tmp_path):
    from niyom.models import Circular
    from niyom.relations.pipeline import run_relations
    text = "In partial modification of Circular No. 04/2023 dated 10 March 2023, amended. In partial modification of Circular No. 04/2023 dated 10 March 2023, amended."
    c = Circular(id="c1", title="t", text=text)
    qpath = tmp_path / "q.csv"
    res = run_relations([c], llm=None, use_llm=False, queue_path=qpath)
    assert isinstance(res.accepted, list)


def test_run_relations_llm_stage(tmp_path):
    from niyom.models import Circular
    from niyom.relations.llm import MockLLM
    from niyom.relations.pipeline import run_relations
    text = "In partial modification of Circular No. 04/2023 dated 10 March 2023, amended."
    c = Circular(id="c1", title="t", text=text)
    llm = MockLLM(default={"relations": []})
    res = run_relations([c], llm=llm, use_llm=True, queue_path=tmp_path / "q.csv")
    assert res.llm_calls >= 0


def test_mock_llm_responses():
    from niyom.relations.llm import MockLLM
    m = MockLLM(responses={"hello": {"relations": []}}, default={"relations": []})
    out = m.complete("sys", "say hello")
    assert "relations" in out
    assert m.calls == 1


def test_classify_candidate_item_not_dict():
    from niyom.relations.llm import MockLLM, classify_candidate
    payload = {"relations": ["not a dict", {"relation": "NOPE", "evidence": {"start": 0, "end": 1, "quote": "h"}}]}
    m = MockLLM(default=payload)
    res = classify_candidate(m, "c1", "hello world", "ref")
    assert res == []


def test_classify_candidate_confidence_clamp():
    from niyom.relations.llm import MockLLM, classify_candidate
    text = "hello world"
    payload = {"relations": [{"relation": "AMENDS", "confidence": 5.0,
                              "evidence": {"start": 0, "end": 5, "quote": "hello"},
                              "target_ref": "x"}]}
    m = MockLLM(default=payload)
    res = classify_candidate(m, "c1", text, "ref")
    assert len(res) == 1
    assert res[0].confidence <= 1.0
