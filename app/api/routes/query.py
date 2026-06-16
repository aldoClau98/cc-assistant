"""
app/api/routes/query.py

Changelog
- 2026-06-08: revisione iniziale endpoint POST /api/query
- 2026-06-08: aggiunta validazione difensiva dell'input
- 2026-06-08: mantenuta risposta stub per MVP
- 2026-06-11: orchestrazione RAG minima end-to-end
- 2026-06-11: memoria temporaneamente disattivata per stabilizzare Sprint 3
- 2026-06-12: aggiunta normalizzazione leggera della risposta del modello
- 2026-06-12: introdotto contenimento del numero di righe della risposta finale
- 2026-06-12: mantenuta compatibilità con QueryResponse e con il flusso attuale
- 2026-06-12: aggiunti guardrail più forti sul formato finale della risposta
- 2026-06-12: separata la validazione della risposta dalla costruzione del prompt
"""

from __future__ import annotations

import logging
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas.query import QueryRequest, QueryResponse
from app.core.prompts import SYSTEM_PROMPT, build_rag_prompt
from app.db.sqlite import get_db, save_query
from app.services.ollama_client import generate_answer
from app.services.retriever import retrieve_chunks

router = APIRouter(prefix="/query", tags=["query"])

logger = logging.getLogger(__name__)

DEFAULT_RETRIEVAL_LIMIT = 4
MAX_CHUNKS_FOR_PROMPT = 2
MAX_ANSWER_LINES = 5
MEMORY_ENABLED = False


def _build_sources(retrieved_chunks: list[dict]) -> list[str]:
    """
    Costruisce l'elenco sintetico delle fonti da restituire nel payload API.

    Mantiene solo valori utili all'utente finale e rimuove duplicati
    preservando l'ordine dei chunk già selezionati dal retrieval.
    """
    sources: list[str] = []

    for chunk in retrieved_chunks:
        title = chunk.get("title")
        chunk_id = chunk.get("chunk_id")

        if title and chunk_id:
            source_value = f"{title} | {chunk_id}"
        elif title:
            source_value = title
        elif chunk_id:
            source_value = chunk_id
        else:
            continue

        if source_value not in sources:
            sources.append(source_value)

    return sources


def _build_references(session_id: str, retrieved_chunks: list[dict]) -> str:
    """
    Costruisce una stringa breve di riferimenti utile per debug e tracciabilità.

    In questa fase Sprint 3 il formato resta semplice e leggibile, senza
    introdurre strutture più complesse o metadati non ancora necessari.
    """
    if not retrieved_chunks:
        return f"session_id={session_id} | Nessun riferimento recuperato"

    refs: list[str] = []

    for chunk in retrieved_chunks:
        title = chunk.get("title", "Fonte sconosciuta")
        chunk_id = chunk.get("chunk_id", "N/A")
        ref = f"{title} ({chunk_id})"

        if ref not in refs:
            refs.append(ref)

    return f"session_id={session_id} | " + " ; ".join(refs)


def _get_primary_source_label(retrieved_chunks: list[dict]) -> str:
    """
    Restituisce una label sintetica della fonte primaria.

    Viene usata come fallback quando il modello non produce correttamente
    la riga finale 'Fonte: ...' oppure quando il formato della risposta
    va ricondotto a uno standard minimo.
    """
    if not retrieved_chunks:
        return "N/A"

    first_chunk = retrieved_chunks[0]
    title = first_chunk.get("title")
    chunk_id = first_chunk.get("chunk_id")

    if title and chunk_id:
        return f"{title} | {chunk_id}"
    if title:
        return title
    if chunk_id:
        return chunk_id
    return "N/A"


def normalize_answer(answer: str) -> str:
    """
    Applica una pulizia lessicale e formale all'output del modello.

    La funzione resta volutamente conservativa: corregge artefatti frequenti
    ma non prova a riscrivere il contenuto in modo intelligente, perché
    quello rischierebbe di spostare logica generativa dentro la route.
    """
    value = (answer or "").strip()

    if not value:
        return "Contesto insufficiente per rispondere in modo affidabile."

    replacements = {
        "dellesecurity": "delle security",
        "requisizioni": "requisiti",
        "l'TOE": "il TOE",
        "security objectivess": "security objectives",
        "fornitoc": "fornito",
        "SFRs del TOE sono definiti": "gli SFR del TOE sono definiti",
    }

    for old, new in replacements.items():
        value = value.replace(old, new)

    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    value = re.sub(r" +\n", "\n", value)

    return value.strip()


def _split_answer_and_source(answer: str) -> tuple[list[str], str | None]:
    """
    Separa il corpo della risposta dalla riga finale 'Fonte:'.

    Questo permette di validare il formato imposto dal prompt senza
    affidarsi ciecamente al modello.
    """
    lines = [line.strip() for line in (answer or "").splitlines() if line.strip()]

    if not lines:
        return [], None

    source_line: str | None = None
    body_lines: list[str] = []

    for line in lines:
        if re.match(r"^Fonte:\s*", line, flags=re.IGNORECASE):
            source_line = re.sub(r"^Fonte:\s*", "", line, flags=re.IGNORECASE).strip()
        else:
            body_lines.append(line)

    return body_lines, source_line


def clip_answer_lines(answer: str, max_lines: int = MAX_ANSWER_LINES) -> str:
    """
    Limita il numero di righe del corpo della risposta.

    La riga 'Fonte:' non viene persa: viene ricostruita separatamente
    dopo il clipping del corpo principale.
    """
    body_lines, source_line = _split_answer_and_source(answer)

    if not body_lines and not source_line:
        return "Contesto insufficiente per rispondere in modo affidabile."

    clipped_body = body_lines[:max_lines]
    rebuilt = "\n\n".join(clipped_body).strip()

    if source_line:
        if rebuilt:
            rebuilt += f"\n\nFonte: {source_line}"
        else:
            rebuilt = f"Fonte: {source_line}"

    return rebuilt.strip()


def ensure_answer_contract(answer: str, retrieved_chunks: list[dict]) -> str:
    """
    Garantisce un contratto minimo sulla risposta finale.

    Regole applicate:
    - il corpo deve esistere;
    - la riga finale 'Fonte:' deve esistere;
    - se manca la fonte, viene aggiunta dalla fonte primaria del retrieval;
    - se il corpo è troppo debole o anomalo, viene restituito fallback.
    """
    primary_source = _get_primary_source_label(retrieved_chunks)
    body_lines, source_line = _split_answer_and_source(answer)

    body_text = "\n\n".join(body_lines).strip()

    if not body_text:
        return (
            "Contesto insufficiente per rispondere in modo affidabile.\n\n"
            f"Fonte: {primary_source}"
        )

    suspicious_markers = [
        "contesto fornit",
        "potrebbe",
        "probabilmente",
        "in generale",
    ]

    lowered_body = body_text.lower()
    suspicious_hits = sum(marker in lowered_body for marker in suspicious_markers)

    if suspicious_hits >= 2 and len(body_text) < 120:
        return (
            "Contesto insufficiente per rispondere in modo affidabile.\n\n"
            f"Fonte: {primary_source}"
        )

    final_source = source_line or primary_source
    return f"{body_text}\n\nFonte: {final_source}".strip()


@router.post("/", response_model=QueryResponse, status_code=status.HTTP_200_OK)
async def query_endpoint(
    request: QueryRequest,
    db: Session = Depends(get_db),
) -> QueryResponse:
    """
    Riceve una query utente, recupera i chunk rilevanti, costruisce
    un prompt RAG, chiama il modello, valida l'output e salva il risultato.

    Responsabilità della route:
    - orchestrazione del flusso applicativo;
    - fallback su retrieval debole o assente;
    - normalizzazione e validazione minima dell'output.

    Responsabilità lasciata al prompt:
    - tono della risposta;
    - struttura desiderata;
    - vincoli semantici di generazione.
    """
    text = request.text.strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Il campo 'text' non può essere vuoto.",
        )

    session_id = request.session_id or str(uuid4())

    logger.info(
        "Query ricevuta | session_id=%s | preview=%s",
        session_id,
        text[:80],
    )

    try:
        retrieved_chunks = retrieve_chunks(
            query=text,
            limit=DEFAULT_RETRIEVAL_LIMIT,
        )
    except Exception as exc:
        logger.exception("Errore nel retrieval | session_id=%s", session_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Errore durante il retrieval: {exc}",
        ) from exc

    retrieved_chunks_for_prompt = retrieved_chunks[:MAX_CHUNKS_FOR_PROMPT]

    memory_items: list[dict[str, str]] = []
    if MEMORY_ENABLED:
        memory_items = []

    weak_retrieval = True
    if retrieved_chunks_for_prompt:
        weak_retrieval = all(
            chunk.get("retrieval_weak", False) for chunk in retrieved_chunks_for_prompt
        )

    if not retrieved_chunks_for_prompt:
        answer = (
            "Contesto insufficiente per rispondere in modo affidabile.\n\n"
            "Fonte: N/A"
        )
    elif weak_retrieval:
        answer = (
            "Contesto insufficiente per rispondere in modo affidabile.\n\n"
            f"Fonte: {_get_primary_source_label(retrieved_chunks_for_prompt)}"
        )
    else:
        prompt = build_rag_prompt(
            user_input=text,
            retrieved_chunks=retrieved_chunks_for_prompt,
            memory_items=memory_items,
        )

        try:
            answer = generate_answer(
                prompt=prompt,
                system_prompt=SYSTEM_PROMPT,
            )
        except Exception as exc:
            logger.exception("Errore nella generazione modello | session_id=%s", session_id)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Errore durante la generazione della risposta: {exc}",
            ) from exc

    answer = normalize_answer(answer)
    answer = clip_answer_lines(answer)
    answer = ensure_answer_contract(
        answer=answer,
        retrieved_chunks=retrieved_chunks_for_prompt,
    )

    save_query(
        db=db,
        session_id=session_id,
        query_text=text,
        response=answer,
    )

    sources = _build_sources(retrieved_chunks_for_prompt)
    references = _build_references(
        session_id=session_id,
        retrieved_chunks=retrieved_chunks_for_prompt,
    )

    return QueryResponse(
        answer=answer,
        sources=sources,
        references=references,
    )
