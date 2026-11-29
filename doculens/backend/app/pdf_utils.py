"""PDF validation, text extraction (PyMuPDF), optional OCR, heading detection, chunking."""
import io
import re
from collections import Counter

import pymupdf  # PyMuPDF

from . import config


class PDFError(Exception):
    """User-facing PDF problem (unsupported, corrupted, unreadable)."""


def validate_pdf_bytes(data: bytes, filename: str) -> None:
    if not filename.lower().endswith(".pdf"):
        raise PDFError("Unsupported file type. Please upload a PDF file.")
    if len(data) == 0:
        raise PDFError("The uploaded file is empty.")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise PDFError(f"File is too large. Maximum size is {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    if not data[:1024].lstrip().startswith(b"%PDF"):
        raise PDFError("Unsupported file type. The file does not look like a valid PDF.")


def _ocr_page(page: "pymupdf.Page") -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as e:  # OCR is optional
        raise PDFError("OCR is enabled but pytesseract/pillow are not installed.") from e
    if config.TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_CMD
    pix = page.get_pixmap(dpi=200)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(img)


# ---------------------------------------------------------------- heading detection (FR-32)

_NUMBERED = re.compile(r"^(\d+(\.\d+){0,3}\.?|[IVX]+\.|[A-Z]\.)\s+\S")
_NUM_PREFIX = re.compile(r"^(\d+(\.\d+){0,3}\.?|[IVX]+\.|[A-Z]\.)\s+")
_KEYWORD = re.compile(
    r"^(abstract|introduction|background|related work|literature review|methodology|methods?|"
    r"materials and methods|experiments?|results?|results and discussion|discussion|conclusions?|"
    r"future work|limitations|references|bibliography|acknowledg\w+|summary|chapter\s+\w+|appendix\b.*)$",
    re.IGNORECASE,
)


def detect_headings(doc: "pymupdf.Document") -> list[dict]:
    """Best-effort chapter/section detection from font size, boldness and common heading keywords."""
    sizes: Counter = Counter()
    lines: list[tuple[int, str, float, bool]] = []
    for pno, page in enumerate(doc, 1):
        try:
            blocks = page.get_text("dict")["blocks"]
        except Exception:
            continue
        for block in blocks:
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                spans = [s for s in line.get("spans", []) if s["text"].strip()]
                if not spans:
                    continue
                text = " ".join(s["text"].strip() for s in spans).strip()
                size = round(max(s["size"] for s in spans), 1)
                bold = all((s["flags"] & 16) or "bold" in s["font"].lower() for s in spans)
                sizes[size] += len(text)
                lines.append((pno, text, size, bold))
    if not lines:
        return []

    body = sizes.most_common(1)[0][0]
    found: list[tuple[int, str, float, bool]] = []
    for pno, text, size, bold in lines:
        if len(text) < 3 or len(text) > 90 or text.isdigit():
            continue
        numbered = bool(_NUMBERED.match(text))
        if text.endswith((",", ";")) or (text.endswith(".") and not numbered):
            continue
        stripped = _NUM_PREFIX.sub("", text).strip()
        is_big = size >= body * 1.15
        is_numbered_bold = bold and numbered and size >= body
        is_keyword = bool(_KEYWORD.match(stripped)) and (bold or size >= body)
        if is_big or is_numbered_bold or is_keyword:
            found.append((pno, text, size, bold))

    # Drop running headers/footers: identical text repeated on many pages
    freq = Counter(t.lower() for _, t, _, _ in found)
    limit = max(3, int(0.3 * max(1, doc.page_count)))
    found = [f for f in found if freq[f[1].lower()] <= limit]

    heading_sizes = sorted({s for _, _, s, _ in found if s >= body * 1.15}, reverse=True)
    out, seen = [], set()
    for pno, text, size, _ in found:
        key = (pno, text.lower())
        if key in seen:
            continue
        seen.add(key)
        level = heading_sizes.index(size) + 1 if size in heading_sizes else 2
        out.append({"title": text, "page_number": pno, "level": min(level, 3)})
    return out[:200]


def extract_pages(path_or_bytes) -> tuple[list[str], bool, list[dict]]:
    """Return (page_texts, used_ocr, headings). Raises PDFError for unusable files.
    OCR is used only for pages without extractable text, and only if enabled."""
    try:
        if isinstance(path_or_bytes, (bytes, bytearray)):
            doc = pymupdf.open(stream=bytes(path_or_bytes), filetype="pdf")
        else:
            doc = pymupdf.open(str(path_or_bytes))
    except Exception as e:
        raise PDFError("The file could not be processed. It may be corrupted.") from e

    if doc.needs_pass:
        doc.close()
        raise PDFError("This PDF is password-protected and cannot be processed.")

    pages, used_ocr = [], False
    try:
        for page in doc:
            text = page.get_text("text").strip()
            if len(text) < 20 and config.ENABLE_OCR:
                try:
                    ocr_text = _ocr_page(page).strip()
                    if ocr_text:
                        text, used_ocr = ocr_text, True
                except PDFError:
                    raise
                except Exception as e:
                    raise PDFError("Text extraction from scanned pages was unsuccessful (OCR failed).") from e
            pages.append(text)
        headings = detect_headings(doc) if any(p.strip() for p in pages) else []
    finally:
        doc.close()

    if not any(p.strip() for p in pages):
        raise PDFError("No usable text was found in this PDF."
                       + ("" if config.ENABLE_OCR else " If it is a scan, enable OCR (ENABLE_OCR=true)."))
    return pages, used_ocr, headings


def chunk_text(text: str, max_chars: int | None = None) -> list[str]:
    """Split a page into chunks on paragraph boundaries, hard-splitting overly long paragraphs."""
    max_chars = max_chars or config.CHUNK_CHARS
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, current = [], ""
    for para in paragraphs:
        para = re.sub(r"\s+", " ", para)
        while len(para) > max_chars:
            cut = para.rfind(" ", 0, max_chars)
            cut = cut if cut > max_chars // 2 else max_chars
            if current:
                chunks.append(current)
                current = ""
            chunks.append(para[:cut].strip())
            para = para[cut:].strip()
        if len(current) + len(para) + 1 <= max_chars:
            current = f"{current} {para}".strip()
        else:
            if current:
                chunks.append(current)
            current = para
    if current:
        chunks.append(current)
    return chunks
