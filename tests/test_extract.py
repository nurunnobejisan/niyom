from __future__ import annotations

from pathlib import Path

from niyom.extract.bijoy import convert, legacy_table_convert
from niyom.extract.encoding import EncodingResult, detect_text_encoding
from niyom.extract.text import content_hash, extract_document, score_quality


def test_detect_text_encoding_unicode():
    er = detect_text_encoding("বাংলা text here", None)
    assert er.kind in ("unicode_bangla", "bijoy_like", "latin", "unknown", "empty")


def test_detect_text_encoding_empty():
    er = detect_text_encoding("", None)
    assert er.kind == "empty"


def test_detect_text_encoding_latin():
    er = detect_text_encoding("hello world", None)
    assert er.kind in ("latin", "unknown")


def test_encoding_result_is_bijoy():
    er = EncodingResult("bijoy_like", 0.1, 0.5, True, 0.7)
    assert er.is_bijoy is True


def test_legacy_table_convert():
    cr = legacy_table_convert("abc")
    assert isinstance(cr.text, str)
    assert cr.method == "builtin"


def test_convert():
    cr = convert("abc")
    assert isinstance(cr.text, str)


def test_content_hash():
    h = content_hash(b"hello")
    assert len(h) == 64


def test_extract_document_unicode():
    p = Path("tests/fixtures/pdf/unicode_bangla.pdf")
    data = p.read_bytes()
    doc = extract_document(data, run_ocr=False)
    assert isinstance(doc.text, str)
    assert doc.page_count >= 1
    assert doc.content_hash


def test_extract_document_english():
    p = Path("tests/fixtures/pdf/english.pdf")
    data = p.read_bytes()
    doc = extract_document(data, run_ocr=False)
    assert "Bangladesh" in doc.text or len(doc.text) > 0


def test_score_quality():
    er = detect_text_encoding("some text content here", None)
    q, flags = score_quality("some text content here", er, [], False)
    assert isinstance(q, float)
    assert isinstance(flags, list)


def test_score_quality_empty():
    er = detect_text_encoding("", None)
    q, flags = score_quality("", er, [], False)
    assert q == 0.0
    assert "empty" in flags


def test_extract_bijoy_fixture():
    p = Path("tests/fixtures/pdf/bijoy_like.pdf")
    data = p.read_bytes()
    doc = extract_document(data, run_ocr=False)
    assert isinstance(doc.text, str)


def test_extract_scanned_fixture():
    p = Path("tests/fixtures/pdf/scanned.pdf")
    data = p.read_bytes()
    doc = extract_document(data, run_ocr=False)
    assert isinstance(doc.text, str)


def test_extracted_doc_usable():
    from niyom.extract.text import EncodingResult, ExtractedDoc
    doc = ExtractedDoc(text="hello", encoding=EncodingResult("latin", 0.0, 0.0, False, 0.9), quality=0.9)
    assert doc.usable is True
    doc2 = ExtractedDoc(text="", encoding=EncodingResult("empty", 0.0, 0.0, False, 1.0), quality=0.0)
    assert doc2.usable is False


def test_score_quality_branches():
    from niyom.extract.encoding import EncodingResult
    from niyom.extract.text import score_quality
    er = EncodingResult("latin", 0.0, 0.0, False, 0.9)
    _q, flags = score_quality("hi", er, None, False)
    assert "very_short" in flags
    _q, flags = score_quality("a" * 50 + "���", er, None, False)
    assert "replacement_chars" in flags
    er2 = EncodingResult("bijoy_like", 0.1, 0.5, True, 0.7)
    _q, flags = score_quality("a" * 120, er2, None, False)
    assert "legacy_encoding" in flags
    er3 = EncodingResult("empty", 0.0, 0.0, False, 1.0)
    _q, flags = score_quality("a" * 120, er3, None, False)
    assert "no_text" in flags
    _q, flags = score_quality("a" * 120, er, [0.3, 0.5], True)
    assert "low_ocr_confidence" in flags
    assert "weak_pages" in flags
    _q, flags = score_quality("...............", er, None, False)
    assert "mostly_symbols" in flags
