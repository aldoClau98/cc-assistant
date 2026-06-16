"""
app/services/retriever.py
- retrieval più robusto per CC Assistant MVP

Obiettivo:
- migliorare il recupero dei chunk per query brevi o ambigue;
- mantenere il comportamento semplice, tracciabile e compatibile con Sprint 2;
- preservare l'output atteso dai moduli successivi.

Changelog v2:
- aggiunta normalizzazione prudente della query;
- aggiunte espansioni controllate per alcune query note;
- aggiunto retrieval multi-query con deduplica per chunk_id;
- aggiunto reranking leggero basato su overlap lessicale;
- mantenuta la struttura dei campi restituiti.

Changelog v3:
- aggiunto boost lessicale sul titolo;
- aggiunto tracciamento della query variant migliore per ogni hit;
- aggiunto flag retrieval_weak per i risultati con score basso;
- ampliate le espansioni controllate per query note;
- mantenuta compatibilità con i campi già usati a valle.

Changelog v4:
- aggiunta classificazione leggera del tipo di query;
- aggiunto boost diverso per query definitorie e valutative;
- mantenuto title boost e segnali di debolezza;
- preservata compatibilità con i campi esposti a valle.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List

from app.services.embeddings import embed_query
from app.services.qdrant_client import (
    DEFAULT_COLLECTION_NAME,
    get_qdrant_client,
    search_points,
)

DEFAULT_TOP_K = 4
LEXICAL_TEXT_WEIGHT = 0.08
TITLE_MATCH_WEIGHT = 0.10
WEAK_RESULT_SCORE_THRESHOLD = 0.62

# v4: piccoli boost aggiuntivi, separati e non invasivi
DEFINITIONAL_QUERY_BOOST = 0.04
VALUATIVE_QUERY_BOOST = 0.06

QUERY_EXPANSIONS = {
    "attack potential": [
        "potential attack",
        "attack potential evaluation",
        "attack potential analysis",
        "basic attack potential",
    ],
    "security functional requirements": [
        "security functional requirement",
        "sfr",
        "security requirements",
        "sfrs",
    ],
    "terms and definitions": [
        "definitions",
        "terminology",
        "glossary",
    ],
    "security assurance requirements": [
        "security assurance requirement",
        "sar",
        "sars",
    ],
    "threat agent": [
        "threat agents",
        "adverse action threat agent",
    ],
}


def normalize_query_text(query: str) -> str:
    """
    Normalizza la query in modo prudente per il retrieval.

    Regole:
    - lowercase;
    - rimozione della punteggiatura non utile;
    - riduzione degli spazi multipli.
    """
    normalized = query.strip().lower()
    normalized = re.sub(r"[^\w\s:/.-]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def tokenize_for_overlap(text: str) -> set[str]:
    """
    Estrae token semplici e stabili da usare per il confronto lessicale.
    """
    return {
        token for token in re.findall(r"\b[a-z0-9]{3,}\b", (text or "").lower())
    }


def build_query_variants(query: str) -> List[str]:
    """
    Costruisce poche varianti controllate della query.

    Ordine:
    1. query originale;
    2. query normalizzata, se diversa;
    3. espansioni note e ad alta confidenza.

    Manteniamo la lista corta per evitare rumore.
    """
    original = query.strip()
    normalized = normalize_query_text(query)

    variants: List[str] = []
    seen = set()

    def add_variant(value: str) -> None:
        clean = value.strip()
        if clean and clean not in seen:
            variants.append(clean)
            seen.add(clean)

    add_variant(original)

    if normalized != original:
        add_variant(normalized)

    for expanded in QUERY_EXPANSIONS.get(normalized, []):
        add_variant(expanded)

    return variants[:5]


# v4: classificazione minima della query, senza toccare il resto del flusso
def detect_query_type(query: str) -> str:
    """
    Classifica la query in modo leggero.

    - definitional: query da glossario/definizione/tipologia.
    - valuative: query più orientate a assurance, attack potential, threat, ecc.
    - general: fallback.
    """
    normalized = normalize_query_text(query)
    tokens = tokenize_for_overlap(normalized)

    definitional_markers = {
        "terms",
        "definitions",
        "definition",
        "terminology",
        "glossary",
        "type",
        "toe",
        "profile",
    }

    valuative_markers = {
        "attack",
        "potential",
        "threat",
        "assurance",
        "residual",
        "vulnerability",
        "evaluation",
        "requirements",
        "security",
        "problem",
        "spd",
    }

    if tokens.intersection(definitional_markers):
        return "definitional"

    if tokens.intersection(valuative_markers):
        return "valuative"

    return "general"


def lexical_overlap_score(query: str, text: str) -> float:
    """
    Calcola l'overlap lessicale query-testo.

    È un correttivo leggero allo score vettoriale:
    aiuta quando il chunk contiene davvero i termini cercati.
    """
    query_tokens = tokenize_for_overlap(query)
    text_tokens = tokenize_for_overlap(text)

    if not query_tokens or not text_tokens:
        return 0.0

    overlap = query_tokens.intersection(text_tokens)
    return len(overlap) / len(query_tokens)


def title_match_score(query: str, title: str) -> float:
    """
    Calcola un bonus semplice sul titolo.

    Nel corpus CC il titolo del documento è spesso informativo
    e può aiutare a separare match precisi da match solo vicini.
    """
    query_tokens = tokenize_for_overlap(query)
    title_tokens = tokenize_for_overlap(title)

    if not query_tokens or not title_tokens:
        return 0.0

    overlap = query_tokens.intersection(title_tokens)
    return len(overlap) / len(query_tokens)


def point_to_hit(point: Any, matched_query_variant: str) -> Dict[str, Any]:
    """
    Converte un punto Qdrant nel formato standard del retriever.
    """
    payload = point.payload or {}

    return {
        "score": float(point.score),
        "chunk_id": payload.get("chunk_id"),
        "doc_id": payload.get("doc_id"),
        "chunk_index": payload.get("chunk_index"),
        "title": payload.get("title"),
        "document_family": payload.get("document_family"),
        "source_path": payload.get("source_path"),
        "character_count": payload.get("character_count"),
        "text": payload.get("text"),
        "matched_query_variant": matched_query_variant,
    }


def run_single_retrieval(
    query: str,
    limit: int,
    collection_name: str,
) -> List[Dict[str, Any]]:
    """
    Esegue un singolo retrieval vettoriale su Qdrant per una query variante.
    """
    client = get_qdrant_client()
    query_vector = embed_query(query)

    result = search_points(
        client=client,
        collection_name=collection_name,
        query_vector=query_vector,
        limit=limit,
    )

    points = getattr(result, "points", result)
    return [point_to_hit(point, matched_query_variant=query) for point in points]


def merge_and_rerank_results(
    original_query: str,
    results_by_variant: Iterable[List[Dict[str, Any]]],
    limit: int,
) -> List[Dict[str, Any]]:
    """
    Unisce, deduplica e riordina i risultati provenienti da più query.

    Regole:
    - deduplica per chunk_id;
    - conserva l'hit con score vettoriale migliore;
    - aggiunge un piccolo boost testuale sul chunk;
    - aggiunge un piccolo boost sul titolo;
    - segnala risultati deboli con retrieval_weak.
    """
    merged: Dict[str, Dict[str, Any]] = {}

    for result_list in results_by_variant:
        for hit in result_list:
            chunk_id = hit.get("chunk_id")
            if not chunk_id:
                continue

            current_score = float(hit.get("score", 0.0))
            previous = merged.get(chunk_id)

            if previous is None:
                merged[chunk_id] = dict(hit)
                continue

            previous_score = float(previous.get("score", 0.0))
            if current_score > previous_score:
                merged[chunk_id] = dict(hit)

    reranked: List[Dict[str, Any]] = []

    # v4: calcolato una volta sola, senza cambiare il flusso
    query_type = detect_query_type(original_query)

    for hit in merged.values():
        vector_score = float(hit.get("score", 0.0))
        text_score = lexical_overlap_score(original_query, hit.get("text", ""))
        title_score = title_match_score(original_query, hit.get("title", ""))

        final_score = (
            vector_score
            + (LEXICAL_TEXT_WEIGHT * text_score)
            + (TITLE_MATCH_WEIGHT * title_score)
        )

        # v4: boost minimo e non distruttivo
        if query_type == "definitional":
            final_score += DEFINITIONAL_QUERY_BOOST * max(text_score, title_score)
        elif query_type == "valuative":
            final_score += VALUATIVE_QUERY_BOOST * text_score

        enriched_hit = dict(hit)
        enriched_hit["score"] = final_score
        enriched_hit["query_type"] = query_type  # v4: campo aggiuntivo, non rompe i precedenti
        enriched_hit["retrieval_weak"] = final_score < WEAK_RESULT_SCORE_THRESHOLD
        reranked.append(enriched_hit)

    reranked.sort(key=lambda item: item.get("score", 0.0), reverse=True)
    return reranked[:limit]


def retrieve_chunks(
    query: str,
    limit: int = DEFAULT_TOP_K,
    collection_name: str = DEFAULT_COLLECTION_NAME,
) -> List[Dict[str, Any]]:
    """
    Recupera i chunk più rilevanti per una query.

    Flusso:
    1. genera poche varianti controllate;
    2. esegue retrieval vettoriale per ogni variante;
    3. unisce i risultati;
    4. applica reranking leggero;
    5. restituisce i top-k finali.
    """
    if not query or not query.strip():
        return []

    query_variants = build_query_variants(query)
    all_results: List[List[Dict[str, Any]]] = []

    for variant in query_variants:
        hits = run_single_retrieval(
            query=variant,
            limit=limit,
            collection_name=collection_name,
        )
        all_results.append(hits)

    return merge_and_rerank_results(
        original_query=query,
        results_by_variant=all_results,
        limit=limit,
    )
