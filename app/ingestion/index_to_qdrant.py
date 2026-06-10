from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.embeddings import embed_texts, get_embedding_dimension
from app.services.qdrant_client import (
    DEFAULT_COLLECTION_NAME,
    build_point,
    get_qdrant_client,
    recreate_collection,
    upsert_points,
)

CHUNKS_FILE = PROJECT_ROOT / "data" / "processed" / "chunks" / "chunks.json"
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", DEFAULT_COLLECTION_NAME)


def load_chunks(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Missing chunks file: {path}")

    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    if not isinstance(data, list):
        raise ValueError("chunks.json must contain a list")

    if not data:
        raise ValueError("chunks.json is empty")

    return data


def make_payload(chunk: Dict[str, Any]) -> Dict[str, Any]:
    text = str(chunk.get("text", "")).strip()
    if not text:
        raise ValueError(f"Chunk without text: {chunk.get('chunk_id')}")

    return {
        "chunk_id": chunk.get("chunk_id"),
        "doc_id": chunk.get("doc_id"),
        "chunk_index": chunk.get("chunk_index"),
        "title": chunk.get("title"),
        "document_family": chunk.get("document_family"),
        "source_path": chunk.get("source_path"),
        "character_count": chunk.get("character_count"),
        "text": text,
    }


def main() -> None:
    print(f"Loading chunks from {CHUNKS_FILE}")
    chunks = load_chunks(CHUNKS_FILE)
    print(f"Loaded {len(chunks)} chunk(s)")

    payloads = [make_payload(chunk) for chunk in chunks]
    texts = [payload["text"] for payload in payloads]

    print("Generating embeddings with nomic-embed-text...")
    vectors = embed_texts(texts)

    if len(vectors) != len(payloads):
        raise RuntimeError(
            f"Embeddings count mismatch: {len(vectors)} != {len(payloads)}"
        )

    vector_size = get_embedding_dimension()
    print(f"Embedding dimension: {vector_size}")

    client = get_qdrant_client()

    print(f"Recreating collection: {COLLECTION_NAME}")
    recreate_collection(
        client=client,
        collection_name=COLLECTION_NAME,
        vector_size=vector_size,
    )

    points = [
        build_point(point_id=index, vector=vector, payload=payload)
        for index, (vector, payload) in enumerate(zip(vectors, payloads))
    ]

    print(f"Uploading {len(points)} point(s) to Qdrant...")
    upsert_points(
        client=client,
        collection_name=COLLECTION_NAME,
        points=points,
        batch_size=64,
    )

    print("Indexing completed successfully.")
    print(f"Collection: {COLLECTION_NAME}")
    print(f"Points uploaded: {len(points)}")


if __name__ == "__main__":
    main()
