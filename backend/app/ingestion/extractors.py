"""Format-specific document text extractors for PDF, DOCX, and TXT."""

from io import BytesIO
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from app.core.exceptions import IngestionError
from app.models.domain import ExtractedSegment
from app.utils.text import normalize_whitespace

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx", ".txt"})


def extract_segments(filename: str, raw_bytes: bytes) -> list[ExtractedSegment]:
    """Extract normalized text segments preserving PDF pages or DOCX headings."""
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise IngestionError(
            f"Unsupported document format '{extension}' for '{filename}'. "
            f"Supported formats: {', '.join(sorted(SUPPORTED_EXTENSIONS))}."
        )

    if not raw_bytes:
        raise IngestionError(f"Document '{filename}' is empty.")

    if extension == ".pdf":
        return _extract_pdf(filename, raw_bytes)
    if extension == ".docx":
        return _extract_docx(filename, raw_bytes)
    return _extract_txt(filename, raw_bytes)


def _extract_pdf(filename: str, raw_bytes: bytes) -> list[ExtractedSegment]:
    """Extract per-page text from PDF while tracking 1-based page numbers."""
    try:
        reader = PdfReader(BytesIO(raw_bytes))
    except Exception as exc:
        raise IngestionError(f"Failed to parse PDF '{filename}': {exc}") from exc

    segments: list[ExtractedSegment] = []
    for page_idx, page in enumerate(reader.pages, start=1):
        text = normalize_whitespace(page.extract_text() or "")
        if text:
            segments.append(ExtractedSegment(text=text, page_number=page_idx))

    if not segments:
        raise IngestionError(
            f"No extractable text found in PDF '{filename}'. "
            "Scanned image-only PDFs require OCR and are not supported in MVP."
        )
    return segments


def _extract_docx(filename: str, raw_bytes: bytes) -> list[ExtractedSegment]:
    """Extract paragraphs and tables from DOCX grouped by heading sections."""
    try:
        doc = Document(BytesIO(raw_bytes))
    except Exception as exc:
        raise IngestionError(f"Failed to parse DOCX '{filename}': {exc}") from exc

    segments: list[ExtractedSegment] = []
    current_heading = ""
    buffer: list[str] = []

    for para in doc.paragraphs:
        text = normalize_whitespace(para.text)
        if not text:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if style_name.startswith("heading"):
            if buffer:
                segments.append(
                    ExtractedSegment(text="\n".join(buffer), section_title=current_heading)
                )
                buffer = []
            current_heading = text
        else:
            buffer.append(text)

    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(
                normalize_whitespace(cell.text) for cell in row.cells if cell.text.strip()
            )
            if row_text:
                buffer.append(row_text)

    if buffer:
        segments.append(ExtractedSegment(text="\n".join(buffer), section_title=current_heading))

    if not segments:
        raise IngestionError(f"No extractable text found in DOCX '{filename}'.")
    return segments


def _extract_txt(filename: str, raw_bytes: bytes) -> list[ExtractedSegment]:
    """Decode UTF-8/BOM plain text policy files."""
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1")

    text = normalize_whitespace(decoded)
    if not text:
        raise IngestionError(f"No extractable text found in TXT '{filename}'.")
    return [ExtractedSegment(text=text)]
