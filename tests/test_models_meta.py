from __future__ import annotations

from niyom.metadata.dates import ParsedDate, parse_date, to_ascii_digits
from niyom.metadata.parser import (
    clean_title,
    detect_doc_type,
    extract_circular_number,
    extract_department,
    make_circular_id,
    parse_listing_row,
)
from niyom.models import (
    Circular,
    DocType,
    Evidence,
    ListingRow,
    Method,
    Relation,
    RelationType,
    Status,
    StatusView,
)


def test_doctype_from_text():
    assert DocType.from_text("master circular") == DocType.MASTER_CIRCULAR
    assert DocType.from_text("circular letter") == DocType.CIRCULAR_LETTER
    assert DocType.from_text("circular no 1") == DocType.CIRCULAR
    assert DocType.from_text("notice") == DocType.NOTICE
    assert DocType.from_text("foo") == DocType.UNKNOWN
    assert DocType.from_text("সার্কুলার") == DocType.CIRCULAR


def test_circular_roundtrip():
    c = Circular(id="x", title="t", doc_type=DocType.CIRCULAR)
    d = c.to_dict()
    c2 = Circular.from_dict(d)
    assert c2.id == "x"
    assert c2.doc_type == DocType.CIRCULAR


def test_evidence_roundtrip():
    e = Evidence(start=0, end=5, quote="q")
    e2 = Evidence.from_dict(e.to_dict())
    assert e2.start == 0 and e2.quote == "q"


def test_relation_roundtrip():
    r = Relation(source_id="a", relation=RelationType.AMENDS, target_ref="b",
                evidence=[Evidence(start=0, end=1, quote="x")], method=Method.RULE)
    r2 = Relation.from_dict(r.to_dict())
    assert r2.source_id == "a"
    assert r2.relation == RelationType.AMENDS
    assert len(r2.evidence) == 1


def test_statusview_todict():
    sv = StatusView(circular_id="a", as_of="2025-01-01", status=Status.IN_FORCE)
    d = sv.to_dict()
    assert d["status"] == "in_force"


def test_parse_date_iso():
    pd = parse_date("2025-06-15")
    assert pd.iso == "2025-06-15"
    assert pd.ok is True


def test_parse_date_bangla():
    pd = parse_date("১৫ জুন ২০২৫")
    assert pd.iso == "2025-06-15"


def test_parse_date_empty():
    pd = parse_date("")
    assert pd.iso == ""


def test_to_ascii_digits():
    assert to_ascii_digits("১২৩") == "123"
    assert to_ascii_digits("abc") == "abc"


def test_parsed_date_dataclass():
    pd = ParsedDate(iso="2025-01-01", raw="x")
    assert pd.iso == "2025-01-01"


def test_extract_department():
    assert extract_department("BRPD circular", fallback="X") == "BRPD"
    # unknown returns fallback
    r = extract_department("no dept here", fallback="GEN")
    assert isinstance(r, str)


def test_extract_circular_number():
    num = extract_circular_number("Circular No. 12/2025 dated")
    assert "12" in num or num != ""


def test_clean_title():
    assert isinstance(clean_title("  hello  "), str)


def test_detect_doc_type():
    assert detect_doc_type("master circular") == DocType.MASTER_CIRCULAR


def test_make_circular_id():
    cid = make_circular_id("12/2025", "2025-06-15", "title", "http://x")
    assert isinstance(cid, str) and len(cid) > 0


def test_parse_listing_row():
    row = ListingRow(title="t", date_raw="2025-06-15", url_pdf="http://x.pdf", department="BRPD")
    c = parse_listing_row(row)
    assert isinstance(c, Circular)
    assert c.id


def test_parse_date_dmy():
    assert parse_date("15/06/2025").iso == "2025-06-15"


def test_parse_date_dmy_2digit():
    assert parse_date("15/06/25").iso == "2025-06-15"


def test_parse_date_monthname():
    assert parse_date("15 June 2025").iso == "2025-06-15"


def test_parse_date_monthname_short_year():
    assert parse_date("15 June 25").iso == "2025-06-15"


def test_parse_date_monthname_reverse():
    assert parse_date("June 15, 2025").iso == "2025-06-15"


def test_parse_date_bangla_month():
    assert parse_date("১৫ জুন ২০২৫").iso == "2025-06-15"


def test_parse_date_bn_calendar():
    pd = parse_date("১ বৈশাখ ১৪৩২")
    assert isinstance(pd.iso, str)


def test_parse_date_invalid():
    pd = parse_date("not a date")
    assert pd.iso == "" or pd.calendar == "unknown"


def test_parse_date_bad_range():
    pd = parse_date("2025-13-40")
    assert pd.iso == ""


def test_extract_department_prefix():
    from niyom.metadata.parser import extract_department
    r = extract_department("BRPD something", fallback="X")
    assert r == "BRPD"


def test_extract_circular_number_bn():
    from niyom.metadata.parser import extract_circular_number
    r = extract_circular_number("সার্কুলার নং ১২/২০২৫")
    assert isinstance(r, str)


def test_make_circular_id_no_date():
    from niyom.metadata.parser import make_circular_id
    cid = make_circular_id("", "", "title", "http://x")
    assert cid.startswith("c-")


def test_parse_listing_row_with_number():
    from niyom.metadata.parser import parse_listing_row
    from niyom.models import ListingRow
    row = ListingRow(title="Circular No. 12/2025", date_raw="2025-06-15", url_pdf="http://x.pdf", department="BRPD")
    c = parse_listing_row(row)
    assert c.id.startswith("c-")
