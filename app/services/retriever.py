from __future__ import annotations

from typing import Any, Dict, List

from app.services.embeddings import embed_query
from app.services.qdrant_client import (
    DEFAULT_COLLECTION_NAME,
    get_qdrant_client,
    search_points,
)

DEFAULT_TOP_K = 4


def retrieve_chunks(
    query: str,
    limit: int = DEFAULT_TOP_K,
    collection_name: str = DEFAULT_COLLECTION_NAME,
) -> List[Dict[str, Any]]:
    client = get_qdrant_client()
    query_vector = embed_query(query)

    result = search_points(
        client=client,
        collection_name=collection_name,
        query_vector=query_vector,
        limit=limit,
    )

    points = getattr(result, "points", result)

    hits: List[Dict[str, Any]] = []
    for point in points:
        payload = point.payload or {}
        hits.append(
            {
                "score": point.score,
                "chunk_id": payload.get("chunk_id"),
                "doc_id": payload.get("doc_id"),
                "chunk_index": payload.get("chunk_index"),
                "title": payload.get("title"),
                "document_family": payload.get("document_family"),
                "source_path": payload.get("source_path"),
                "character_count": payload.get("character_count"),
                "text": payload.get("text"),
            }
        )

    return hits
