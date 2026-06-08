"""
Changelog
- 2026-06-08: revisione iniziale endpoint POST /api/query
- 2026-06-08: aggiunta validazione difensiva dell'input
- 2026-06-08: mantenuta risposta stub per MVP
"""

import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas.query import QueryRequest, QueryResponse
from app.db.sqlite import get_db, get_session_queries, save_query

router = APIRouter(prefix="/query", tags=["query"])

logger = logging.getLogger(__name__)


@router.post("/", response_model=QueryResponse, status_code=status.HTTP_200_OK)
async def query_endpoint(
    request: QueryRequest,
    db: Session = Depends(get_db),
) -> QueryResponse:
    """
    Riceve una query utente, recupera uno storico minimo di sessione,
    salva la richiesta nel database e restituisce una risposta stub.

    In questa fase MVP la logica di retrieval e generazione reale
    verrà integrata in uno step successivo.
    """
    text = request.text.strip()
    if not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Il campo 'text' non può essere vuoto.",
        )

    session_id = request.session_id or str(uuid4())

    history = get_session_queries(
        db=db,
        session_id=session_id,
        limit=3,
    )

    logger.info(
        "Query ricevuta | session_id=%s | history=%s | preview=%s",
        session_id,
        len(history),
        text[:80],
    )

    answer = f"Risposta MVP per: {text[:100]}"

    save_query(
        db=db,
        session_id=session_id,
        query_text=text,
        response=answer,
    )

    return QueryResponse(
        answer=answer,
        sources=["CC:2022 Part 1", "CEM:2022"],
        references=f"session_id={session_id}",
    )
