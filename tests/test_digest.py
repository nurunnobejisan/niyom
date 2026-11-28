"""Tests for effective-date extraction and digest."""

from __future__ import annotations

from niyom.metadata.dates import extract_effective_date
from niyom.digest import build_digest_text, filter_by_topic
from niyom.models import Circular


def test_extract_effective_date_english():
    text = "This circular is effective from 15 June 2025. Banks shall comply."
    assert extract_effective_date(text) == "2025-06-15"


def test_extract_effective_date_bangla():
    text = "এই সার্কুলার কার্যকর তারিখ ১৫ জুন ২০২৫ হতে প্রযোজ্য।"
    assert extract_effective_date(text) == "2025-06-15"


def test_extract_effective_date_none():
    assert extract_effective_date("no date here") == ""


def test_filter_by_topic():
    c1 = Circular(id="a", title="t", topics=["loan"])
    c2 = Circular(id="b", title="t", topics=["fx"])
    assert [c.id for c in filter_by_topic([c1, c2], ["loan"])] == ["a"]
    assert [c.id for c in filter_by_topic([c1, c2], None)] == ["a", "b"]


def test_build_digest_text():
    c = Circular(id="a", title="Loan rule", date="2025-06-15", department="BRPD",
                 pdf_url="http://x.pdf", topics=["loan"])
    text = build_digest_text([c])
    assert "Loan rule" in text
    assert "http://x.pdf" in text
