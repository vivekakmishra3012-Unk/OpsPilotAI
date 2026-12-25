"""Structure-aware chunking with overlap, contextual heading prefix, and dedup hashing."""

import hashlib
from dataclasses import dataclass

from app.rag.parser import ParsedSegment


@dataclass(frozen=True)
class DocumentChunk:
    chunk_index: int
    page_number: int | None
    section_heading: str | None
    content: str
    content_hash: str
    token_count: int


def estimate_tokens(text: str) -> int:
    """Fast deterministic token approximation (~4 chars/token for English technical prose)."""
    return max(1, (len(text) + 3) // 4)


def _split_segment_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    if len(text) <= chunk_size:
        return [text]

    pieces: list[str] = []
    start = 0
    total = len(text)
    step = max(1, chunk_size - overlap)

    while start < total:
        end = min(total, start + chunk_size)
        if end < total:
            # Prefer clean boundary (paragraph -> line -> sentence -> word)
            window = text[start:end]
            for sep in ("\n\n", "\n", ". ", " "):
                pos = window.rfind(sep)
                if pos > chunk_size * 0.45:
                    end = start + pos + len(sep)
                    break
        chunk_text = text[start:end].strip()
        if chunk_text:
            pieces.append(chunk_text)
        if end >= total:
            break
        start = max(start + 1, end - overlap) if end - overlap > start else start + step

    return pieces


def chunk_segments(
    segments: list[ParsedSegment],
    *,
    document_title: str,
    chunk_size_chars: int = 2000,
    chunk_overlap_chars: int = 300,
    contextual_prefix: bool = True,
) -> list[DocumentChunk]:
    """Convert parsed segments into deduplicated, overlapping chunks with metadata."""
    if chunk_size_chars < 100:
        raise ValueError("chunk_size_chars must be at least 100.")
    if chunk_overlap_chars < 0 or chunk_overlap_chars >= chunk_size_chars:
        raise ValueError("chunk_overlap_chars must be >= 0 and < chunk_size_chars.")

    chunks: list[DocumentChunk] = []
    seen_hashes: set[str] = set()
    index = 0

    for seg in segments:
        raw_pieces = _split_segment_text(seg.text, chunk_size_chars, chunk_overlap_chars)
        for piece in raw_pieces:
            if contextual_prefix:
                prefix_parts = [f"Document: {document_title}"]
                if seg.section_heading:
                    prefix_parts.append(f"Section: {seg.section_heading}")
                if seg.page_number is not None:
                    prefix_parts.append(f"Page: {seg.page_number}")
                full_content = f"[{' | '.join(prefix_parts)}]\n{piece}"
            else:
                full_content = piece

            digest = hashlib.sha256(full_content.encode("utf-8")).hexdigest()
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)

            chunks.append(
                DocumentChunk(
                    chunk_index=index,
                    page_number=seg.page_number,
                    section_heading=seg.section_heading,
                    content=full_content,
                    content_hash=digest,
                    token_count=estimate_tokens(full_content),
                )
            )
            index += 1

    return chunks
