"""Source plugin protocol and base implementation for circular intake."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Protocol

from niyom.models import ListingRow


def _load_normalizer() -> Callable[..., str] | None:
    """Optional normalizer; never a hard dependency for import."""
    try:
        from banglish_normalizer import normalize
    except Exception:  # pragma: no cover
        return None
    return normalize


_bn_normalize = _load_normalizer()


class Source(Protocol):
    name: str
    source_version: str = "1"

    def listing_urls(self) -> list[str]:
        ...

    def parse_listing(self, html: str, source_page: str) -> list[ListingRow]:
        ...

    def make_id(self, ref_no: str, url: str, readable: str = "") -> str:
        """Idempotent circular id. `readable` is an optional human-readable
        base (e.g. 'c-brpd-12-2025'); when provided it is combined with a
        short hash of ref_no + url."""
        ...

    def normalize_text(self, text: str) -> str:
        """Normalize extracted text (default: banglish-normalizer NFC + digits)."""
        ...


def short_hash(ref_no: str, url: str, n: int = 6) -> str:
    seed = f"{(ref_no or '').strip()}|{(url or '').strip()}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:n]


def hash_id(ref_no: str, url: str, prefix: str = "c") -> str:
    return f"{prefix}-{short_hash(ref_no, url, 12)}"


def make_readable_id(readable: str, ref_no: str, url: str) -> str:
    """Human-readable base + short hash, e.g. 'c-brpd-12-2025-a1b2c3'."""
    base = (readable or "").strip()
    suffix = short_hash(ref_no, url, 6)
    if base:
        return f"{base}-{suffix}"
    return f"c-{short_hash(ref_no, url, 12)}"


class BaseSource:
    """Convenience base class with sensible defaults for make_id/normalize_text.

    Subclasses implement listing_urls() and parse_listing().
    """

    name: str = "source"
    source_version: str = "1"

    def make_id(self, ref_no: str, url: str, readable: str = "") -> str:
        return make_readable_id(readable, ref_no, url)

    def normalize_text(self, text: str) -> str:
        if not text:
            return text
        if _bn_normalize is not None:
            try:
                return _bn_normalize(text, digits_to="bn")
            except Exception:
                return text
        return text

    def listing_urls(self) -> list[str]:  # pragma: no cover
        raise NotImplementedError

    def parse_listing(self, html: str, source_page: str) -> list[ListingRow]:  # pragma: no cover
        raise NotImplementedError
