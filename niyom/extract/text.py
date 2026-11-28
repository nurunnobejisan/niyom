"""PDF → text: PyMuPDF text layer → Bijoy conversion → optional OCR → quality.

`extract_document` is the single entry point used by the pipeline:

    bytes --(fitz)--> raw text + fonts
          --(detect)--> encoding kind
          --(bijoy)--> unicode text (when legacy)
          --(ocr)--> fallback when there is no text layer (optional extra)
          --(quality)--> score 0..1 + flags
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

import pymupdf as fitz

from niyom.extract.bijoy import convert
from niyom.extract.encoding import EncodingResult, detect_text_encoding


@dataclass
class ExtractedDoc:
    text: str
    encoding: EncodingResult
    quality: float
    flags: list[str] = field(default_factory=list)
    font_names: list[str] = field(default_factory=list)
    page_count: int = 0
    ocr_used: bool = False
    per_page_confidence: list[float] = field(default_factory=list)
    content_hash: str = ""

    @property
    def usable(self) -> bool:
        return self.quality >= 0.4 and bool(self.text.strip())


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _page_fonts(page: fitz.Page) -> list[str]:
    names: list[str] = []
    try:
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    n = span.get("font", "")
                    if n and n not in names:
                        names.append(n)
    except Exception:
        pass
    return names


def extract_document(pdf_bytes: bytes, run_ocr: bool = True) -> ExtractedDoc:
    """Full extraction path for one PDF."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        page_count = doc.page_count
        texts: list[str] = []
        font_names: list[str] = []
        for page in doc:  # type: ignore[attr-defined]
            texts.append(page.get_text("text"))
            for f in _page_fonts(page):
                if f not in font_names:
                    font_names.append(f)
        raw_text = "\n".join(texts)
    finally:
        doc.close()

    encoding = detect_text_encoding(raw_text, font_names)
    ocr_used = False
    per_page: list[float] = []
    flags: list[str] = []

    if encoding.kind == "empty" and run_ocr:
        ocr_result = _ocr_pages(pdf_bytes)
        if ocr_result is not None:
            raw_text, per_page, ocr_used = ocr_result
            encoding = detect_text_encoding(raw_text, font_names)
            flags.append("ocr")

    if encoding.is_bijoy:
        conv = convert(raw_text)
        if conv.confidence >= 0.5:
            raw_text = conv.text
            flags.append(f"bijoy_converted:{conv.method}")
        else:
            flags.append("bijoy_low_confidence")

    if encoding.kind == "empty":
        flags.append("no_text_layer")

    quality, qflags = score_quality(raw_text, encoding, per_page, ocr_used)
    flags.extend(qflags)
    return ExtractedDoc(
        text=raw_text.strip(),
        encoding=encoding,
        quality=quality,
        flags=sorted(set(flags)),
        font_names=font_names,
        page_count=page_count,
        ocr_used=ocr_used,
        per_page_confidence=per_page,
        content_hash=content_hash(pdf_bytes),
    )


# --- Optional OCR -----------------------------------------------------------

def _ocr_pages(pdf_bytes: bytes) -> tuple[str, list[float], bool] | None:
    """OCR every page with tesseract ben+eng. Returns None when unavailable."""
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        return None
    try:
        import shutil

        if shutil.which("tesseract") is None:
            return None
    except Exception:
        return None
    texts: list[str] = []
    confidences: list[float] = []
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        try:
            for page in doc:  # type: ignore[attr-defined]
                pix = page.get_pixmap(dpi=200)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                data = pytesseract.image_to_data(
                    img, lang="ben+eng", output_type=pytesseract.Output.DICT
                )
                page_text = " ".join(
                    w for w, conf in zip(data["text"], data["conf"], strict=False)
                    if w and str(conf).lstrip("-").isdigit() and float(conf) >= 0
                )
                texts.append(page_text)
                numeric = [
                    float(c) for c in data["conf"]
                    if str(c).lstrip("-").isdigit() and float(c) >= 0
                ]
                confidences.append(
                    round(sum(numeric) / len(numeric) / 100.0, 3) if numeric else 0.0
                )
        finally:
            doc.close()
    except Exception:
        return None
    return "\n".join(texts), confidences, True


# --- Quality ----------------------------------------------------------------

_DIGITS_ONLY = re.compile(r"[\d\s]{10,}")
_REPLACEMENT_RUNS = re.compile(r"(�){3,}")


def score_quality(
    text: str,
    encoding: EncodingResult,
    per_page_confidence: list[float] | None = None,
    ocr_used: bool = False,
) -> tuple[float, list[str]]:
    """Heuristic 0..1 quality score plus flags for review."""
    flags: list[str] = []
    stripped = text.strip()
    if not stripped:
        return 0.0, ["empty"]
    score = 1.0
    length = len(stripped)
    if length < 100:
        score -= 0.3
        flags.append("very_short")
    if _REPLACEMENT_RUNS.search(stripped):
        score -= 0.3
        flags.append("replacement_chars")
    if encoding.kind == "bijoy_like":
        score -= 0.2
        flags.append("legacy_encoding")
    if encoding.kind == "empty":
        score -= 0.5
        flags.append("no_text")
    if per_page_confidence:
        avg = sum(per_page_confidence) / len(per_page_confidence)
        if avg < 0.6:
            score -= 0.3
            flags.append("low_ocr_confidence")
        if any(c < 0.4 for c in per_page_confidence):
            flags.append("weak_pages")
    if ocr_used:
        score -= 0.1
    # Pages that are only digits/whitespace look like broken extraction
    alnum = sum(ch.isalnum() for ch in stripped)
    if alnum / length < 0.3:
        score -= 0.3
        flags.append("mostly_symbols")
    return round(max(0.0, min(1.0, score)), 3), flags
