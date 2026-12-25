"""Unit and security tests for Phase 2 ingestion, validation, storage, and hybrid RAG."""

import uuid
from pathlib import Path

import httpx
import pytest

from app.integrations.storage import LocalObjectStorage, ObjectStorageError
from app.integrations.vector import TenantFilterError, build_tenant_filter
from app.main import app
from app.rag.chunker import chunk_segments
from app.rag.embeddings import LocalHashEmbeddingProvider
from app.rag.parser import ParsedSegment, parse_document
from app.rag.retrieval import (
    RetrievalCandidate,
    assess_evidence_sufficiency,
    format_untrusted_context,
    reciprocal_rank_fusion,
    verify_citations,
)
from app.rag.validation import FileValidationError, validate_upload


def test_upload_validation_rejects_spoofed_executable_and_empty_files() -> None:
    with pytest.raises(FileValidationError, match="Unsupported"):
        validate_upload("script.exe", b"MZ\x90\x00test")

    with pytest.raises(FileValidationError, match="Executable"):
        validate_upload("manual.pdf", b"MZ\x90\x00fake-pdf-exe")

    with pytest.raises(FileValidationError, match="valid PDF header"):
        validate_upload("corrupt.pdf", b"NOT A REAL PDF FILE")

    with pytest.raises(FileValidationError, match="empty"):
        validate_upload("empty.txt", b"")

    with pytest.raises(FileValidationError, match="exceeds maximum"):
        validate_upload("huge.txt", b"a" * 200, max_size_bytes=100)

    ok = validate_upload("Pump_Manual.txt", b"Radial vibration limit is 7.1 mm/s.")
    assert ok.file_ext == "txt"
    assert len(ok.sha256) == 64


def test_local_storage_blocks_path_traversal(tmp_path: Path) -> None:
    store = LocalObjectStorage(tmp_path)
    org_id = uuid.uuid4()
    key = store.build_key(org_id, "txt")
    assert key.startswith(f"orgs/{org_id}/documents/")
    store.put_bytes(key, b"bearing spec")
    assert store.get_bytes(key) == b"bearing spec"
    store.delete(key)

    with pytest.raises(ObjectStorageError):
        store.put_bytes("../../escape.txt", b"evil")


def test_parser_and_chunker_preserve_pages_and_deduplicate() -> None:
    txt = b"Bearing SKF 6310-2RS must not exceed 85 C.\n\nCheck lubrication every 500 hours."
    segs = parse_document("txt", txt)
    assert len(segs) == 1
    assert segs[0].page_number == 1

    # CSV parses into markdown table
    csv_bytes = b"sensor,limit,unit\nvibration_rms,7.1,mm/s\ntemp,85,C\n"
    csv_segs = parse_document("csv", csv_bytes)
    assert "| vibration_rms | 7.1 | mm/s |" in csv_segs[0].text

    # Identical duplicate segment should be deduplicated
    dup_segs = [
        ParsedSegment(page_number=1, section_heading="Limits", text="Max temp is 85 C. " * 20),
        ParsedSegment(page_number=1, section_heading="Limits", text="Max temp is 85 C. " * 20),
    ]
    chunks = chunk_segments(
        dup_segs,
        document_title="Motor M-102 Manual",
        chunk_size_chars=250,
        chunk_overlap_chars=40,
    )
    assert len(chunks) >= 1
    hashes = [c.content_hash for c in chunks]
    assert len(hashes) == len(set(hashes))
    assert "Motor M-102 Manual" in chunks[0].content


@pytest.mark.asyncio
async def test_local_hash_embedding_dimension_and_similarity() -> None:
    provider = LocalHashEmbeddingProvider(dimension=256)
    vecs = await provider.embed_documents([
        "machine M-102 radial vibration bearing fault",
        "canteen lunch menu pasta salad",
    ])
    q = await provider.embed_query("M-102 bearing vibration")
    assert len(q) == 256
    dot_relevant = sum(a * b for a, b in zip(q, vecs[0], strict=True))
    dot_irrelevant = sum(a * b for a, b in zip(q, vecs[1], strict=True))
    assert dot_relevant > dot_irrelevant


def test_tenant_filter_requires_organization_id() -> None:
    with pytest.raises(TenantFilterError):
        build_tenant_filter("")
    with pytest.raises(TenantFilterError):
        build_tenant_filter("   ")

    flt = build_tenant_filter("org-123", equipment_id="eq-456", category="manual")
    keys = {c.key for c in flt.must}  # type: ignore[union-attr]
    assert {"organization_id", "is_latest_version", "equipment_id", "category"} == keys


def test_rrf_fusion_sufficiency_and_citation_verification() -> None:
    c_both = RetrievalCandidate(
        chunk_id="c1", document_id="d1", file_name="M102.pdf", page_number=4,
        category="manual", equipment_id="e1", content="Limit is 7.1 mm/s", dense_score=0.9,
    )
    c_dense = RetrievalCandidate(
        chunk_id="c2", document_id="d1", file_name="M102.pdf", page_number=5,
        category="manual", equipment_id="e1", content="Lubricate bearings", dense_score=0.8,
    )
    c_lex = RetrievalCandidate(
        chunk_id="c1", document_id="d1", file_name="M102.pdf", page_number=4,
        category="manual", equipment_id="e1", content="Limit is 7.1 mm/s", lexical_score=0.7,
    )
    fused = reciprocal_rank_fusion([c_both, c_dense], [c_lex], k=60)
    assert fused[0].chunk_id == "c1"
    assert set(fused[0].sources) == {"dense", "lexical"}
    assert fused[0].citation_id == "CIT-1"

    assert assess_evidence_sufficiency(fused, min_rrf_score=0.012) == "sufficient"
    assert assess_evidence_sufficiency([], min_rrf_score=0.012) == "insufficient"

    verified, removed = verify_citations(["CIT-1", "CIT-99", "CIT-1"], fused)
    assert verified == ["CIT-1"]
    assert removed == ["CIT-99"]

    ctx = format_untrusted_context(fused[:1])
    assert '<untrusted_source id="CIT-1"' in ctx
    assert "</untrusted_source>" in ctx


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/documents"),
        ("POST", "/api/v1/documents/search"),
        ("DELETE", f"/api/v1/documents/{uuid.uuid4()}"),
    ],
)
async def test_document_routes_require_authentication(method: str, path: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.request(method, path)
    assert res.status_code == 401
