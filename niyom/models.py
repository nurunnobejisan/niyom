"""Core data models for Niyom.

Everything that flows through the pipeline — a crawled listing row, an extracted
document, a relation with evidence — is expressed here with plain dataclasses so
the package stays dependency-light and easy to test.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class DocType(str, Enum):
    CIRCULAR = "circular"
    CIRCULAR_LETTER = "circular_letter"
    MASTER_CIRCULAR = "master_circular"
    NOTICE = "notice"
    UNKNOWN = "unknown"

    @classmethod
    def from_text(cls, text: str) -> DocType:
        t = text.lower()
        if "master circular" in t:
            return cls.MASTER_CIRCULAR
        if "circular letter" in t or "সার্কুলার লেটার" in text:
            return cls.CIRCULAR_LETTER
        if "circular" in t or "সার্কুলার" in text:
            return cls.CIRCULAR
        if "notice" in t or "নোটিশ" in text:
            return cls.NOTICE
        return cls.UNKNOWN


class RelationType(str, Enum):
    AMENDS = "AMENDS"
    SUPERSEDES = "SUPERSEDES"
    REPEALS = "REPEALS"
    REFERS_TO = "REFERS_TO"
    CLARIFIES = "CLARIFIES"
    EXTENDS_DEADLINE = "EXTENDS_DEADLINE"


class Status(str, Enum):
    IN_FORCE = "in_force"
    AMENDED = "amended"
    SUPERSEDED = "superseded"
    REPEALED = "repealed"


class Method(str, Enum):
    RULE = "rule"
    LLM = "llm"
    HUMAN = "human"


@dataclass
class ListingRow:
    """One row parsed from a Bangladesh Bank circular listing page."""

    title: str
    date_raw: str
    url_pdf: str | None = None
    url_html: str | None = None
    english_available: bool = True
    bangla_available: bool = True
    source_page: str = ""
    department: str = ""


@dataclass
class Circular:
    """A single circular / circular letter, normalized."""

    id: str
    title: str = ""
    title_bn: str = ""
    title_en: str = ""
    number: str = ""
    date: str = ""  # ISO YYYY-MM-DD (issue date)
    department: str = ""
    source: str = ""
    doc_type: DocType = DocType.UNKNOWN
    languages: list[str] = field(default_factory=lambda: ["bn"])
    source_url: str = ""  # canonical source (listing or PDF)
    pdf_url: str = ""
    content_hash: str = ""
    text: str = ""
    text_lang: str = "bn"
    quality: float = 0.0
    quality_flags: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    fetched_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["doc_type"] = self.doc_type.value
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Circular:
        d = dict(d)
        d["doc_type"] = DocType(d.get("doc_type", "unknown"))
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in d.items() if k in known})


@dataclass
class Evidence:
    """A character-offset span into the source text backing a relation."""

    start: int
    end: int
    quote: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Evidence:
        return cls(start=int(d["start"]), end=int(d["end"]), quote=str(d["quote"]))


@dataclass
class Relation:
    """A directed edge between two circulars (target may be unresolved)."""

    source_id: str
    relation: RelationType
    target_ref: str  # free-text reference as written in the source
    target_id: str = ""  # resolved circular id ("" = unresolved)
    evidence: list[Evidence] = field(default_factory=list)
    confidence: float = 0.0
    method: Method = Method.RULE
    affected_section: str = ""
    effective_date: str = ""  # ISO date this relation takes effect ("" = unknown)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["relation"] = self.relation.value
        d["method"] = self.method.value
        d["evidence"] = [e.to_dict() for e in self.evidence]
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Relation:
        d = dict(d)
        d["relation"] = RelationType(d["relation"])
        d["method"] = Method(d.get("method", "rule"))
        d["evidence"] = [Evidence.from_dict(e) for e in d.get("evidence", [])]
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in d.items() if k in known})


@dataclass
class StatusView:
    """Result of status_as_of(): the state of a circular on a given date."""

    circular_id: str
    as_of: str
    status: Status
    chain: list[str] = field(default_factory=list)  # circular ids in causal order
    superseded_by: str = ""
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d
