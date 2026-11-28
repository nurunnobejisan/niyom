"""Niyom (নিয়ম) — an open, time-aware knowledge graph of Bangladesh Bank and
BFIU circulars.

    >>> from niyom import Niyom
    >>> n = Niyom.load()                       # needs data/niyom.db
    >>> n.search("loan rescheduling", as_of="2025-06-30")

Not legal or compliance advice — always verify against the original circular
(linked in every result). See DATA_STATEMENT.md.
"""

from niyom.core import Niyom
from niyom.models import (
    Circular,
    DocType,
    Evidence,
    Method,
    Relation,
    RelationType,
    Status,
    StatusView,
)

__version__ = "0.5.0"

__all__ = [
    "Circular",
    "DocType",
    "Evidence",
    "Method",
    "Niyom",
    "Relation",
    "RelationType",
    "Status",
    "StatusView",
    "__version__",
]
