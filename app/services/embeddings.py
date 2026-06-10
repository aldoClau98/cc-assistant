from __future__ import annotations

import os
from typing import List

import requests
"""
il path api/embed si riferisce al path di ollama dove ci sono i modelli di embedded
"""
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
EMBED_BATCH_SIZE = int(os.getenv("EMBED_BATCH_SIZE", "32"))
EMBED_TIMEOUT = int(os.getenv("EMBED_TIMEOUT", "600"))


def _post_embed(inputs: str | List[str]) -> List[List[float]]:
    response = requests.post(
        f"{OLLAMA_BASE_URL}/api/embed",
        json={
            "model": EMBEDDING_MODEL,
            "input": inputs,
        },
        timeout=EMBED_TIMEOUT,
    )
    response.raise_for_status()

    data = response.json()
    embeddings = data.get("embeddings")

    if not embeddings:
        raise RuntimeError("Ollama did not return embeddings")

    if isinstance(inputs, str):
        return [embeddings[0]]

    return embeddings


def get_embedding_dimension() -> int:
    probe = _post_embed("Common Criteria 2022")[0]
    return len(probe)


def embed_texts(texts: List[str]) -> List[List[float]]:
    clean_texts = [text.strip() for text in texts if isinstance(text, str) and text.strip()]
    if not clean_texts:
        return []

    all_embeddings: List[List[float]] = []

    for start in range(0, len(clean_texts), EMBED_BATCH_SIZE):
        batch = clean_texts[start:start + EMBED_BATCH_SIZE]
        batch_embeddings = _post_embed(batch)
        all_embeddings.extend(batch_embeddings)
        print(
            f"Embedded batch {start // EMBED_BATCH_SIZE + 1} "
            f"({len(batch)} chunk)"
        )

    return all_embeddings


def embed_query(text: str) -> List[float]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Query text is empty")

    return _post_embed(text.strip())[0]
