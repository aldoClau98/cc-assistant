from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

DEFAULT_COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "cc_2022_corpus")


def get_qdrant_client() -> QdrantClient:
    qdrant_url = os.getenv("QDRANT_URL")
    qdrant_api_key = os.getenv("QDRANT_API_KEY")

    if qdrant_url:
        return QdrantClient(url=qdrant_url, api_key=qdrant_api_key)

    qdrant_host = os.getenv("QDRANT_HOST", "localhost")
    qdrant_port = int(os.getenv("QDRANT_PORT", "6333"))
    return QdrantClient(host=qdrant_host, port=qdrant_port, api_key=qdrant_api_key)


def ensure_collection(
    client: QdrantClient,
    collection_name: str,
    vector_size: int,
) -> None:
    existing = {collection.name for collection in client.get_collections().collections}
    if collection_name in existing:
        return

    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
    )


def recreate_collection(
    client: QdrantClient,
    collection_name: str,
    vector_size: int,
) -> None:
    existing = {collection.name for collection in client.get_collections().collections}
    if collection_name in existing:
        client.delete_collection(collection_name=collection_name)

    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
    )


def build_point(
    point_id: int,
    vector: List[float],
    payload: Dict[str, Any],
) -> PointStruct:
    return PointStruct(
        id=point_id,
        vector=vector,
        payload=payload,
    )


def upsert_points(
    client: QdrantClient,
    collection_name: str,
    points: List[PointStruct],
    batch_size: int = 64,
) -> None:
    for start in range(0, len(points), batch_size):
        batch = points[start:start + batch_size]
        client.upsert(
            collection_name=collection_name,
            points=batch,
            wait=True,
        )


def search_points(
    client: QdrantClient,
    collection_name: str,
    query_vector: List[float],
    limit: int = 4,
    query_filter: Optional[Any] = None,
):
    return client.query_points(
        collection_name=collection_name,
        query=query_vector,
        limit=limit,
        query_filter=query_filter,
        with_payload=True,
    )
