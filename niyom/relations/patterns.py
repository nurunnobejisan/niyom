"""Bilingual regex patterns for reference and relation-cue extraction.

Every pattern is tested in tests/test_relations.py against realistic English
and Bangla circular phrasing. Patterns capture *character offsets* so the rule
stage can attach an evidence span to every relation it emits — a relation
without evidence is never stored (hard rule).

English cues                    Bangla cues
-----------------------------   --------------------------------
in partial modification of      আংশিক সংশোধনক্রমে / আংশিকভাবে সংশোধন
hereby amended                  সংশোধন করা হলো
superseded by / stands superseded  প্রতিস্থাপিত / এর পরিবর্তে
repealed / stands repealed      রহিত / বাতিল
clarification                   ব্যাখ্যা / পরিষ্কারীকরণ
deadline extended to            সময়সীমা বৃদ্ধি / তারিখ বৃদ্ধি করা হলো
circular no. X dated ...        সার্কুলার নং X, তারিখ ...
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from niyom.models import RelationType

# --- Reference patterns (who is being talked about) -------------------------

REFERENCE_PATTERNS: list[re.Pattern[str]] = [
    # English: "Circular No. 12 dated 15 June 2025", "BRPD Circular 4/2024"
    re.compile(
        r"(?P<ref>(?:[A-Z]{2,8}\s+)?(?:Master\s+)?Circular\s*(?:No\.?|Number|#)?\s*"
        r"[0-9]+(?:\s*[./-]\s*[0-9]+)*(?:\s*(?:dated|of|on)\s+"
        r"\d{1,2}[\s/-]+[A-Za-z]{3,9}[\s/-]+\d{2,4})?)",
        re.I,
    ),
    # English: "this Circular" is not resolvable on its own — skipped.
    # Bangla: "সার্কুলার নং ১২/২০২৫, তারিখ ১৫ জুন ২০২৫"
    re.compile(
        r"(?P<ref>(?:[A-Z]{2,8}\s+)?(?:মাস্টার\s+)?সার্কুলার\s*(?:নং|নম্বর)?\s*"
        r"[০-৯]+(?:\s*[./-]\s*[০-৯]+)*(?:\s*,?\s*তারিখ\s*"
        r"\d{1,2}\s*[A-Za-zািীুূৃেৈোৌংঃঁ]*\s*\d{2,4})?)",
        re.I,
    ),
    # English: "circular letter ... No. 9"
    re.compile(
        r"(?P<ref>Circular\s+Letter\s*(?:No\.?|#)?\s*[0-9]+(?:\s*[./-]\s*[0-9]+)*)",
        re.I,
    ),
]

# --- Relation cues (what kind of relation) ----------------------------------

@dataclass
class Cue:
    relation: RelationType
    pattern: re.Pattern[str]
    confidence: float = 0.75


RELATION_CUES: list[Cue] = [
    # --- AMENDS ---
    Cue(
        RelationType.AMENDS,
        re.compile(
            r"(?:in\s+partial\s+modification\s+of|hereby\s+amended\s+in\s+part|"
            r"amend(?:ed|s|ing)?\s+(?:the\s+)?(?:provisions?\s+)?(?:of\s+)?)",
            re.I,
        ),
        0.8,
    ),
    Cue(
        RelationType.AMENDS,
        re.compile(
            r"(?:আংশিক\s+সংশোধনক্রমে|আংশিকভাবে\s+সংশোধন|"
            r"সংশোধন\s+(?:করা\s+হলো|করা\s+যায়)|সংশোধনী)",
            re.I,
        ),
        0.8,
    ),
    # --- SUPERSEDES ---
    Cue(
        RelationType.SUPERSEDES,
        re.compile(
            r"(?:supersed(?:es|ed|ing)\s+the|stands?\s+superseded\s+by|"
            r"replaced\s+by|in\s+supersession\s+of)",
            re.I,
        ),
        0.85,
    ),
    Cue(
        RelationType.SUPERSEDES,
        re.compile(r"(?:প্রতিস্থাপিত|এর\s+পরিবর্তে|স্থলাভিষিক্ত)", re.I),
        0.85,
    ),
    # --- REPEALS ---
    Cue(
        RelationType.REPEALS,
        re.compile(
            r"(?:hereby\s+repealed|stands?\s+repealed|revoke[sd]?|"
            r"cancel(?:led|s)?\s+(?:the\s+)?(?:entire\s+)?)",
            re.I,
        ),
        0.85,
    ),
    Cue(
        RelationType.REPEALS,
        re.compile(r"(?:রহিত\s+করা\s+হলো|বাতিল\s+করা\s+হলো|বাতিল\s+প্রদত্ত|রহিত)", re.I),
        0.85,
    ),
    # --- CLARIFIES ---
    Cue(
        RelationType.CLARIFIES,
        re.compile(
            r"(?:for\s+clarification|clarif(?:ies|ied)\s+that|"
            r"in\s+response\s+to\s+(?:a\s+)?query|to\s+clarify)",
            re.I,
        ),
        0.7,
    ),
    Cue(
        RelationType.CLARIFIES,
        re.compile(r"(?:ব্যাখ্যা\s+করা\s+হলো|পরিষ্কারীকরণ|ব্যাখ্যামূলক|জিজ্ঞাসার\s+জবাবে)", re.I),
        0.7,
    ),
    # --- EXTENDS_DEADLINE ---
    Cue(
        RelationType.EXTENDS_DEADLINE,
        re.compile(
            r"(?:deadline\s+(?:is\s+)?extended\s+(?:upto|until|to)|"
            r"time\s+limit\s+(?:is\s+)?extended|last\s+date\s+(?:is\s+)?extended|"
            r"extended\s+(?:the\s+)?(?:last\s+)?date)",
            re.I,
        ),
        0.8,
    ),
    Cue(
        RelationType.EXTENDS_DEADLINE,
        re.compile(
            r"(?:সময়সীমা\s+(?:বৃদ্ধি|দৈর্ঘ্য)|তারিখ\s+বৃদ্ধি\s+করা\s+হলো|"
            r"শেষ\s+তারিখ\s+(?:বৃদ্ধি|বাড়ানো)|সময়সীমা\s+বাড়ানো\s+হলো)",
            re.I,
        ),
        0.8,
    ),
    # --- REFERS_TO (weakest cue: mentions another circular without a verb) ---
    Cue(
        RelationType.REFERS_TO,
        re.compile(r"(?:as\s+per\s+|refer\s+to|please\s+refer|উল্লেখিত|উক্ত\s+সার্কুলার)", re.I),
        0.55,
    ),
]

# Cue must appear within this many characters before/after a reference for the
# rule stage to pair them into one relation.
CUE_WINDOW = 300
