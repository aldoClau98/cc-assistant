# Endpoint POST /api/query per l'MVP.
# Qui arriva la domanda dell'utente dalla UI o da Swagger.

import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas.query import QueryRequest, QueryResponse
from app.db.sqlite import get_db, get_session_queries, save_query

# Router dedicato alle query dell'assistente.
# In main.py viene montato sotto /api, quindi la route finale è /api/query/
router = APIRouter(prefix="/query", tags=["query"])


@router.post("/", response_model=QueryResponse, status_code=status.HTTP_200_OK)
async def query_endpoint(request: QueryRequest, db: Session = Depends(get_db)):
    """
    Riceve una query utente, salva la richiesta in SQLite
    e restituisce una risposta stub.
    """
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="Text required")

    # Se l'utente non passa session_id, ne generiamo uno.
    session_id = request.session_id or str(uuid4())

    # Recupera memoria breve per debug / step successivi.
    history = get_session_queries(db, session_id=session_id, limit=3)

    logging.info(
        f"Query ricevuta: {request.text[:50]}... | session_id={session_id} | history={len(history)}"
    )

    # Stub MVP: in sprint successivo verrà sostituito con retriever + Ollama.
    answer = f"Risposta per '{request.text[:100]}...' [CC:2022/CEM:2022]"

    # Salva query e risposta nel DB.
    save_query(
        db=db,
        session_id=session_id,
        query_text=request.text,
        response=answer,
    )

    return QueryResponse(
        answer=answer,
        sources=["CC:2022 §8.3", "CEM:2022 §4.2"],
        references=f"Refs MVP | session_id={session_id}"
    )
