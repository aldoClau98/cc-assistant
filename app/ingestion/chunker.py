"""
app/ingestion/chunker.py

Versione 3 - chunking specifico per CC:2022 Part 1

Obiettivo:
- leggere il documento già normalizzato;
- dividerlo in chunk coerenti e riutilizzabili;
- preservare metadati semplici ma utili al retrieval;
- produrre un output adatto a embedding e indicizzazione in Qdrant.

Principio guida:
- meno "chunking intelligente" fragile;
- più regole semplici, leggibili e controllabili;
- preservare prima i paragrafi, poi le frasi, e solo infine usare un fallback per caratteri.

Changelog v3:
- mantenuta struttura coerente con normalize_text.py;
- resi robusti i path tramite PROJECT_ROOT;
- aggiunto split dei paragrafi troppo lunghi a livello di frase;
- aggiunto fallback a finestre di caratteri per frasi eccezionalmente lunghe;
- migliorato il controllo dei chunk oversize;
- aggiunto merge finale del chunk troppo piccolo quando possibile;
- arricchiti i metadata con chunking_profile e parametri di chunking.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INPUT_FILE = PROJECT_ROOT / "data" / "processed" / "normalized" / "normalized_documents.json"
OUTPUT_FILE = PROJECT_ROOT / "data" / "processed" / "chunks" / "chunks.json"

MAX_CHUNK_CHARS = 1800
MIN_CHUNK_CHARS = 400
OVERLAP_UNITS = 1
MAX_PARAGRAPH_CHARS = 1200
MAX_SENTENCE_CHARS = 500


def split_into_paragraphs(text: str) -> List[str]:
    """
    Divide il testo sui doppi ritorni a capo.
    È la prima unità logica da preservare perché arriva dalla fase di normalizzazione.
    """
    paragraphs = [p.strip() for p in text.split("\n\n")]
    return [p for p in paragraphs if p]


def split_paragraph_into_sentences(paragraph: str) -> List[str]:
    """
    Prova a spezzare un paragrafo in frasi in modo semplice.
    Non è NLP avanzato: usiamo una regex prudente per evitare complessità inutile.
    """
    sentence_candidates = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", paragraph.strip())
    sentences = [s.strip() for s in sentence_candidates if s.strip()]

    if not sentences:
        return [paragraph.strip()]

    return sentences


def split_long_sentence(sentence: str, max_chars: int = MAX_SENTENCE_CHARS) -> List[str]:
    """
    Fallback finale per frasi eccezionalmente lunghe.
    Se una frase supera la soglia, la spezza su spazi vicini al limite;
    se non trova uno spazio utile, spezza comunque per caratteri.
    """
    if len(sentence) <= max_chars:
        return [sentence]

    parts: List[str] = []
    start = 0

    while start < len(sentence):
        end = min(start + max_chars, len(sentence))

        if end < len(sentence):
            split_at = sentence.rfind(" ", start, end)
            if split_at > start + 100:
                end = split_at

        part = sentence[start:end].strip()
        if part:
            parts.append(part)

        if end <= start:
            end = min(start + max_chars, len(sentence))

        start = end

    return parts


def split_long_paragraph(paragraph: str, max_chars: int = MAX_PARAGRAPH_CHARS) -> List[str]:
    """
    Se un paragrafo è troppo lungo, tenta prima uno split per frasi.
    Se anche una singola frase resta troppo lunga, applica un fallback per caratteri.
    """
    if len(paragraph) <= max_chars:
        return [paragraph]

    sentences = split_paragraph_into_sentences(paragraph)
    expanded_sentences: List[str] = []

    for sentence in sentences:
        expanded_sentences.extend(split_long_sentence(sentence))

    units: List[str] = []
    current_parts: List[str] = []

    for sentence in expanded_sentences:
        candidate = " ".join(current_parts + [sentence]).strip()

        if current_parts and len(candidate) > max_chars:
            units.append(" ".join(current_parts).strip())
            current_parts = [sentence]
        else:
            current_parts.append(sentence)

    if current_parts:
        units.append(" ".join(current_parts).strip())

    return [u for u in units if u]


def expand_paragraphs(paragraphs: List[str]) -> List[str]:
    """
    Espande i paragrafi troppo lunghi in unità più piccole.
    Ordine desiderato:
    1. paragrafo intero se già ragionevole;
    2. gruppi di frasi se il paragrafo è troppo lungo;
    3. fallback per caratteri se una frase è anomala.
    """
    expanded: List[str] = []

    for paragraph in paragraphs:
        expanded.extend(split_long_paragraph(paragraph))

    return expanded


def build_chunk_id(doc_id: str, chunk_index: int) -> str:
    return f"{doc_id}::chunk_{chunk_index:04d}"


def build_chunk_metadata(text: str) -> Dict[str, Any]:
    return {
        "character_count": len(text),
        "paragraph_count": len([p for p in text.split("\n\n") if p.strip()]),
        "chunking_profile": "v3_part1_paragraph_first",
        "max_chunk_chars": MAX_CHUNK_CHARS,
        "min_chunk_chars": MIN_CHUNK_CHARS,
        "overlap_units": OVERLAP_UNITS,
    }


def make_chunk(
    doc_id: str,
    chunk_index: int,
    title: str,
    document_family: str,
    source_path: str,
    text: str,
) -> Dict[str, Any]:
    """
    Costruisce la struttura standard del chunk con i metadati minimi utili.
    """
    clean_text = text.strip()
    metadata = build_chunk_metadata(clean_text)

    return {
        "chunk_id": build_chunk_id(doc_id, chunk_index),
        "doc_id": doc_id,
        "chunk_index": chunk_index,
        "title": title,
        "document_family": document_family,
        "source_path": source_path,
        "text": clean_text,
        "character_count": metadata["character_count"],
        "metadata": metadata,
    }


def finalize_chunk_sequence(
    raw_chunks: List[Dict[str, Any]],
    doc_id: str,
    title: str,
    document_family: str,
    source_path: str,
) -> List[Dict[str, Any]]:
    """
    Se l'ultimo chunk è troppo piccolo, prova a fonderlo con il precedente
    senza superare troppo il limite massimo.
    Poi rigenera gli indici in modo deterministico.
    """
    if not raw_chunks:
        return []

    merged_chunks = list(raw_chunks)

    if len(merged_chunks) >= 2:
        last_text = merged_chunks[-1]["text"].strip()
        prev_text = merged_chunks[-2]["text"].strip()
        candidate = f"{prev_text}\n\n{last_text}".strip()

        if len(last_text) < MIN_CHUNK_CHARS and len(candidate) <= MAX_CHUNK_CHARS:
            merged_chunks[-2]["text"] = candidate
            merged_chunks.pop()

    finalized: List[Dict[str, Any]] = []

    for new_index, chunk in enumerate(merged_chunks):
        finalized.append(
            make_chunk(
                doc_id=doc_id,
                chunk_index=new_index,
                title=title,
                document_family=document_family,
                source_path=source_path,
                text=chunk["text"],
            )
        )

    return finalized


def build_chunks_for_document(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Costruisce i chunk finali per un documento normalizzato.
    L'algoritmo accumula unità testuali fino alla soglia massima
    e mantiene un overlap leggero solo se non provoca oversize.
    """
    doc_id = str(doc.get("doc_id", "unknown_doc"))
    source_path = str(doc.get("source_path", ""))
    title = str(doc.get("title", ""))
    document_family = str(doc.get("document_family", ""))
    text = str(doc.get("text", "")).strip()

    if not text:
        return []

    paragraphs = split_into_paragraphs(text)
    units = expand_paragraphs(paragraphs)

    raw_chunks: List[Dict[str, Any]] = []
    current_units: List[str] = []
    chunk_index = 0

    for unit in units:
        candidate_parts = current_units + [unit]
        candidate_text = "\n\n".join(candidate_parts).strip()

        if current_units and len(candidate_text) > MAX_CHUNK_CHARS:
            chunk_text = "\n\n".join(current_units).strip()

            if chunk_text:
                raw_chunks.append(
                    make_chunk(
                        doc_id=doc_id,
                        chunk_index=chunk_index,
                        title=title,
                        document_family=document_family,
                        source_path=source_path,
                        text=chunk_text,
                    )
                )
                chunk_index += 1

            overlap_units = current_units[-OVERLAP_UNITS:] if current_units else []
            restarted_units = overlap_units + [unit]
            restarted_text = "\n\n".join(restarted_units).strip()

            if len(restarted_text) <= MAX_CHUNK_CHARS:
                current_units = restarted_units
            else:
                current_units = [unit]
        else:
            current_units.append(unit)

    if current_units:
        final_chunk_text = "\n\n".join(current_units).strip()

        if final_chunk_text:
            if len(final_chunk_text) > MAX_CHUNK_CHARS:
                raise ValueError(
                    f"Final chunk exceeds MAX_CHUNK_CHARS for document {doc_id}: "
                    f"{len(final_chunk_text)} > {MAX_CHUNK_CHARS}"
                )

            raw_chunks.append(
                make_chunk(
                    doc_id=doc_id,
                    chunk_index=chunk_index,
                    title=title,
                    document_family=document_family,
                    source_path=source_path,
                    text=final_chunk_text,
                )
            )

    for chunk in raw_chunks:
        if chunk["character_count"] > MAX_CHUNK_CHARS:
            raise ValueError(
                f"Oversize chunk generated: {chunk['chunk_id']} -> "
                f"{chunk['character_count']} chars"
            )

    return finalize_chunk_sequence(
        raw_chunks=raw_chunks,
        doc_id=doc_id,
        title=title,
        document_family=document_family,
        source_path=source_path,
    )

def main() -> None:
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Missing input file: {INPUT_FILE}")

    normalized_documents = json.loads(INPUT_FILE.read_text(encoding="utf-8"))
    all_chunks: List[Dict[str, Any]] = []

    for doc in normalized_documents:
        doc_chunks = build_chunks_for_document(doc)
        all_chunks.extend(doc_chunks)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        json.dumps(all_chunks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Created {len(all_chunks)} chunk(s) into {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
