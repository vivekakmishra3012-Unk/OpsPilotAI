"""Multi-format document parser preserving page numbers, headings, and tables."""

import csv
import io
import re
from dataclasses import dataclass

from docx import Document as DocxDocument
from openpyxl import load_workbook
from pypdf import PdfReader


class DocumentParseError(RuntimeError):
    """Raised when document parsing fails due to corrupted or unreadable content."""


@dataclass(frozen=True)
class ParsedSegment:
    """Logical page or sheet extracted from an uploaded document."""

    page_number: int | None
    section_heading: str | None
    text: str


def normalize_text(text: str) -> str:
    """Normalize line endings, excessive whitespace, and invisible control chars."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _parse_pdf(content: bytes) -> list[ParsedSegment]:
    try:
        reader = PdfReader(io.BytesIO(content))
    except Exception as exc:
        raise DocumentParseError(f"Failed to read PDF: {type(exc).__name__}") from exc

    segments: list[ParsedSegment] = []
    for idx, page in enumerate(reader.pages, start=1):
        raw = page.extract_text() or ""
        text = normalize_text(raw)
        if text:
            segments.append(ParsedSegment(page_number=idx, section_heading=None, text=text))
    if not segments:
        raise DocumentParseError("PDF contains no extractable text (possibly scanned image).")
    return segments


def _parse_docx(content: bytes) -> list[ParsedSegment]:
    try:
        doc = DocxDocument(io.BytesIO(content))
    except Exception as exc:
        raise DocumentParseError(f"Failed to read DOCX: {type(exc).__name__}") from exc

    segments: list[ParsedSegment] = []
    current_heading: str | None = None
    buffer: list[str] = []

    def _flush() -> None:
        text = normalize_text("\n".join(buffer))
        if text:
            segments.append(
                ParsedSegment(page_number=1, section_heading=current_heading, text=text)
            )
        buffer.clear()

    for para in doc.paragraphs:
        txt = para.text.strip()
        if not txt:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if style_name.startswith("heading"):
            _flush()
            current_heading = txt[:280]
        else:
            buffer.append(txt)

    for table in doc.tables:
        rows = [[cell.text.strip().replace("\n", " ") for cell in r.cells] for r in table.rows]
        if rows:
            header = "| " + " | ".join(rows[0]) + " |"
            sep = "| " + " | ".join(["---"] * len(rows[0])) + " |"
            body = ["| " + " | ".join(r) + " |" for r in rows[1:]]
            buffer.append("\n".join([header, sep, *body]))

    _flush()
    if not segments:
        raise DocumentParseError("DOCX contains no extractable text.")
    return segments


def _parse_txt(content: bytes) -> list[ParsedSegment]:
    try:
        decoded = content.decode("utf-8")
    except UnicodeDecodeError:
        decoded = content.decode("latin-1", errors="replace")
    text = normalize_text(decoded)
    if not text:
        raise DocumentParseError("Text file contains no readable content.")
    return [ParsedSegment(page_number=1, section_heading=None, text=text)]


def _parse_csv(content: bytes) -> list[ParsedSegment]:
    try:
        decoded = content.decode("utf-8")
    except UnicodeDecodeError:
        decoded = content.decode("latin-1", errors="replace")
    reader = csv.reader(io.StringIO(decoded))
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not rows:
        raise DocumentParseError("CSV contains no rows.")
    header = rows[0]
    md_lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * len(header)) + " |",
    ]
    for r in rows[1:500]:  # Cap preview lines per document chunking
        md_lines.append("| " + " | ".join(cell.strip() for cell in r) + " |")
    return [
        ParsedSegment(
            page_number=1,
            section_heading="CSV Table Data",
            text=normalize_text("\n".join(md_lines)),
        )
    ]


def _parse_xlsx(content: bytes) -> list[ParsedSegment]:
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise DocumentParseError(f"Failed to read XLSX: {type(exc).__name__}") from exc

    segments: list[ParsedSegment] = []
    for idx, sheet_name in enumerate(wb.sheetnames, start=1):
        ws = wb[sheet_name]
        rows = []
        for row in ws.iter_rows(values_only=True, max_row=500):
            if any(v is not None and str(v).strip() for v in row):
                rows.append(["" if v is None else str(v).strip() for v in row])
        if not rows:
            continue
        md_lines = [
            "| " + " | ".join(rows[0]) + " |",
            "| " + " | ".join(["---"] * len(rows[0])) + " |",
            *["| " + " | ".join(r) + " |" for r in rows[1:]],
        ]
        segments.append(
            ParsedSegment(
                page_number=idx,
                section_heading=f"Sheet: {sheet_name}",
                text=normalize_text("\n".join(md_lines)),
            )
        )
    wb.close()
    if not segments:
        raise DocumentParseError("XLSX workbook contains no readable cells.")
    return segments


def parse_document(file_ext: str, content: bytes) -> list[ParsedSegment]:
    """Dispatch document bytes to the appropriate format parser."""
    ext = file_ext.lower().lstrip(".")
    if ext == "pdf":
        return _parse_pdf(content)
    if ext == "docx":
        return _parse_docx(content)
    if ext == "txt":
        return _parse_txt(content)
    if ext == "csv":
        return _parse_csv(content)
    if ext == "xlsx":
        return _parse_xlsx(content)
    raise DocumentParseError(f"Unsupported extension for parsing: {ext}")
