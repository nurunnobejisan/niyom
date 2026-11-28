"""Bilingual topic taxonomy + multi-label tagging.

Tagging = keyword rules (fast, explainable, offline) + optional LLM stage
(same MockLLM pattern as relations — never called in tests). Human spot-checks
are recorded via `niyom review`/manual edits; the taxonomy itself is meant to
be extended by contributors (label: topic-taxonomy).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from niyom.models import Circular


@dataclass(frozen=True)
class Topic:
    slug: str
    name_en: str
    name_bn: str
    keywords_en: tuple[str, ...] = ()
    keywords_bn: tuple[str, ...] = ()

    @property
    def keywords(self) -> list[str]:
        return list(self.keywords_en) + list(self.keywords_bn)


TAXONOMY: tuple[Topic, ...] = (
    Topic(
        "loan-classification",
        "Loan classification & provisioning",
        "ঋণ শ্রেণিবিন্যাস ও প্রভিশনিং",
        ("loan classification", "provisioning", "sub-standard", "doubtful",
         "bad debt", "classify loans"),
        ("ঋণ শ্রেণিবিন্যাস", "প্রভিশনিং", "খারাপ ঋণ", "সাব-স্ট্যান্ডার্ড"),
    ),
    Topic(
        "rescheduling",
        "Rescheduling & restructuring",
        "পুনঃসময় নির্ধারণ ও পুনর্গঠন",
        ("reschedul", "restructur", "reschedule of loans"),
        ("পুনঃসময়", "পুনর্গঠন", "ঋণ পুনঃনির্ধারণ"),
    ),
    Topic(
        "foreign-exchange",
        "Foreign exchange",
        "বৈদেশিক বাণিজ্য",
        ("foreign exchange", "export", "import", "remittance", "fcy", "lc ",
         "letter of credit", "forex"),
        ("বৈদেশিক মুদ্রা", "রপ্তানি", "আমদানি", "প্রবাসী আয়", "এলসি"),
    ),
    Topic(
        "aml-cft",
        "AML / CFT",
        "অর্থ পাচার ও সন্ত্রাসমূলক অর্থায়ন প্রতিরোধ",
        ("money laundering", "terrorist financing", "aml", "cft", "fatf",
         "suspicious transaction", "kyc", "customer due diligence"),
        ("অর্থ পাচার", "সন্ত্রাসী অর্থায়ন", "সন্দেহজনক লেনদেন", "কেওয়াইসি"),
    ),
    Topic(
        "mfs",
        "Mobile financial services",
        "মোবাইল আর্থিক সেবা",
        ("mobile financial", "mfs", "bkash", "nagad", "rocket", "mobile banking",
         "agent cash-in"),
        ("মোবাইল আর্থিক", "এমএফএস", "মোবাইল ব্যাংকিং"),
    ),
    Topic(
        "agent-banking",
        "Agent banking",
        "এজেন্ট ব্যাংকিং",
        ("agent banking", "agent", "banking agent"),
        ("এজেন্ট ব্যাংকিং", "এজেন্ট"),
    ),
    Topic(
        "interest-rate",
        "Interest rate",
        "সুদের হার",
        ("interest rate", "lending rate", "deposit rate", "repo rate",
         "policy rate", "bangla bond"),
        ("সুদের হার", "নীতিগত সুদহার"),
    ),
    Topic(
        "capital-adequacy",
        "Capital adequacy & risk",
        "মূলধন পর্যাপ্ততা ও ঝুঁকি",
        ("capital adequacy", "car ", "basel", "risk-weighted", "tier-1",
         "capital base"),
        ("মূলধন পর্যাপ্ততা", "ব্যাসেল", "ঝুঁকি ভিত্তিক"),
    ),
    Topic(
        "ict-cyber",
        "ICT & cybersecurity",
        "তথ্যপ্রযুক্তি ও সাইবার নিরাপত্তা",
        ("cyber security", "cybersecurity", "ict", "digital banking",
         "data security", "phishing", "incident"),
        ("সাইবার নিরাপত্তা", "তথ্যপ্রযুক্তি", "ডিজিটাল ব্যাংকিং"),
    ),
    Topic(
        "green-finance",
        "Green & sustainable finance",
        "সবুজ ও টেকসই অর্থায়ন",
        ("green finance", "sustainable finance", "climate", "esg",
         "green banking", "renewable"),
        ("সবুজ অর্থায়ন", "টেকসই অর্থায়ন", "জলবায়ু"),
    ),
    Topic(
        "sme",
        "SME finance",
        "ক্ষুদ্র ও মাঝারি উদ্যোগ",
        ("sme", "small and medium", "cottage", "micro enterprise"),
        ("ক্ষুদ্র", "মাঝারি উদ্যোগ", "এসএমই"),
    ),
    Topic(
        "islamic-banking",
        "Islamic banking",
        "ইসলামী ব্যাংকিং",
        ("islamic banking", "shariah", "murabaha", "musharaka", "ijara",
         "sukuk", "bay"),
        ("ইসলামী ব্যাংকিং", "শরিয়াহ", "মুরাবাহা", "মুশারাকা"),
    ),
    Topic(
        "customer-service",
        "Customer service & complaints",
        "গ্রাহক সেবা ও অভিযোগ",
        ("customer service", "complaint", "grievance", "helpline",
         "customer rights"),
        ("গ্রাহক সেবা", "অভিযোগ", "গ্রাহক অধিকার"),
    ),
    Topic(
        "bank-governance",
        "Bank governance & management",
        "ব্যাংক শাসন ব্যবস্থাপনা",
        ("board of directors", "ceo", "managing director", "governance",
         "appointment of directors", "remuneration"),
        ("পরিচালনা পরিষদ", "শাসন ব্যবস্থাপনা", "ব্যবস্থাপক"),
    ),
    Topic(
        "bfiu",
        "BFIU reporting & compliance",
        "বিএফআইইউ প্রতিবেদন ও সম্মতি",
        ("bfiu", "transaction report", "str", "ctr", "cash transaction report",
         "go report", "bimonthly"),
        ("বিএফআইইউ", "লেনদেন প্রতিবেদন", "নগদ লেনদেন"),
    ),
    Topic(
        "financial-inclusion",
        "Financial inclusion",
        "অর্থায়ন অন্তর্ভুক্তিমূলককরণ",
        ("financial inclusion", "unbanked", "branchless", "mobile account",
         "last mile"),
        ("অর্থায়ন অন্তর্ভুক্তি", "আনব্যাংকড", "শাখাহীন"),
    ),
    Topic(
        "general-operations",
        "General banking operations",
        "সাধারণ ব্যাংকিং কার্যক্রম",
        ("banking regulation", "circular", "general", "amendment"),
        ("ব্যাংকিং নিয়ন্ত্রণ", "সাধারণ"),
    ),
)

_BY_SLUG = {t.slug: t for t in TAXONOMY}


def catalog() -> list[Topic]:
    return list(TAXONOMY)


def get_topic(slug: str) -> Topic | None:
    return _BY_SLUG.get(slug)


@dataclass
class TagResult:
    topics: list[str] = field(default_factory=list)
    matched: dict[str, list[str]] = field(default_factory=dict)  # slug -> hits


def tag_text(text: str, min_hits: int = 1) -> TagResult:
    """Multi-label keyword tagging. `matched` records which keywords fired."""
    if not text:
        return TagResult()
    lower = text.lower()
    result = TagResult()
    for topic in TAXONOMY:
        hits: list[str] = []
        for kw in topic.keywords:
            if re.search(rf"(?<![a-z0-9]){re.escape(kw.lower())}(?![a-z0-9])", lower):
                hits.append(kw)
        if len(hits) >= min_hits:
            result.topics.append(topic.slug)
            result.matched[topic.slug] = hits
    return result


def tag_circular(c: Circular) -> TagResult:
    """Tag from title first; fall back to a text window (title+head of text)."""
    seed = c.title or ""
    result = tag_text(seed, min_hits=1)
    if not result.topics and c.text:
        result = tag_text(c.text[:4000], min_hits=2)
    return result
