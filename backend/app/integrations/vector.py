"""Tenant-isolated Qdrant vector repository.

SECURITY INVARIANT: Every search and delete operation requires a non-empty
organization_id and unconditionally injects it into Qdrant's `must` filter.
"""

import uuid
from dataclasses import dataclass
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from app.core.config import get_settings


class TenantFilterError(ValueError):
    """Raised if a vector operation attempts to run without organization scoping."""


@dataclass(frozen=True)
class VectorHit:
    point_id: str
    score: float
    payload: dict[str, Any]


def build_tenant_filter(
    organization_id: str,
    *,
    equipment_id: str | None = None,
    category: str | None = None,
    only_latest: bool = True,
) -> Filter:
    """Construct a mandatory organization-scoped Qdrant Filter."""
    org = (organization_id or "").strip()
    if not org:
        raise TenantFilterError("organization_id is mandatory for all Qdrant operations.")

    must_conditions: list[FieldCondition] = [
        FieldCondition(key="organization_id", match=MatchValue(value=org))
    ]
    if only_latest:
        must_conditions.append(
            FieldCondition(key="is_latest_version", match=MatchValue(value=True))
        )
    if equipment_id:
        must_conditions.append(
            FieldCondition(key="equipment_id", match=MatchValue(value=equipment_id))
        )
    if category:
        must_conditions.append(
            FieldCondition(key="category", match=MatchValue(value=category))
        )
    return Filter(must=must_conditions)


class TenantVectorRepository:
    """Qdrant repository enforcing tenant pre-filtering and vector dimension checks."""

    def __init__(self, client: QdrantClient, collection: str, expected_dim: int) -> None:
        self.client = client
        self.collection = collection
        self.expected_dim = expected_dim

    def ensure_collection(self) -> None:
        existing = {c.name for c in self.client.get_collections().collections}
        if self.collection in existing:
            info = self.client.get_collection(self.collection)
            vectors = info.config.params.vectors
            if isinstance(vectors, VectorParams) and vectors.size != self.expected_dim:
                raise ValueError(
                    f"Qdrant collection '{self.collection}' has dim {vectors.size}, "
                    f"but active embedding dim is {self.expected_dim}."
                )
            return

        self.client.create_collection(
            collection_name=self.collection,
            vectors_config=VectorParams(size=self.expected_dim, distance=Distance.COSINE),
        )
        for field_name in ("organization_id", "document_id", "equipment_id", "category"):
            self.client.create_payload_index(
                collection_name=self.collection,
                field_name=field_name,
                field_schema=PayloadSchemaType.KEYWORD,
            )
        self.client.create_payload_index(
            collection_name=self.collection,
            field_name="is_latest_version",
            field_schema=PayloadSchemaType.BOOL,
        )

    def upsert_points(
        self,
        organization_id: str,
        points: list[tuple[uuid.UUID, list[float], dict[str, Any]]],
    ) -> None:
        org = (organization_id or "").strip()
        if not org:
            raise TenantFilterError("organization_id is mandatory for upsert_points.")
        structs = []
        for point_id, vector, payload in points:
            if len(vector) != self.expected_dim:
                raise ValueError(f"Expected vector dim {self.expected_dim}, got {len(vector)}.")
            safe_payload = {**payload, "organization_id": org}
            structs.append(PointStruct(id=str(point_id), vector=vector, payload=safe_payload))
        if structs:
            self.client.upsert(collection_name=self.collection, points=structs, wait=True)

    def search(
        self,
        organization_id: str,
        query_vector: list[float],
        *,
        limit: int = 20,
        equipment_id: str | None = None,
        category: str | None = None,
        only_latest: bool = True,
    ) -> list[VectorHit]:
        tenant_filter = build_tenant_filter(
            organization_id,
            equipment_id=equipment_id,
            category=category,
            only_latest=only_latest,
        )
        response = self.client.query_points(
            collection_name=self.collection,
            query=query_vector,
            query_filter=tenant_filter,
            limit=limit,
            with_payload=True,
        )
        return [
            VectorHit(
                point_id=str(pt.id),
                score=float(pt.score),
                payload=dict(pt.payload or {}),
            )
            for pt in response.points
        ]

    def delete_document_vectors(self, organization_id: str, document_id: str) -> None:
        org = (organization_id or "").strip()
        if not org:
            raise TenantFilterError("organization_id is mandatory for delete_document_vectors.")
        flt = Filter(
            must=[
                FieldCondition(key="organization_id", match=MatchValue(value=org)),
                FieldCondition(key="document_id", match=MatchValue(value=document_id)),
            ]
        )
        self.client.delete(collection_name=self.collection, points_selector=flt, wait=True)


def get_vector_repository() -> TenantVectorRepository:
    """Factory creating a TenantVectorRepository configured from settings."""
    settings = get_settings()
    client = QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key or None,
        timeout=5.0,
    )
    return TenantVectorRepository(
        client=client,
        collection=settings.qdrant_collection,
        expected_dim=settings.embedding_dim,
    )
