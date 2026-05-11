#endpoint

from fastapi import APIRouter, status, HTTPException
from app.api.schemas.query import QueryRequest, QueryResponse  # Reuse models
import logging

router = APIRouter(prefix="/query", tags=["query"])

@router.post("/", response_model=QueryResponse, status_code=status.HTTP_200_OK)
async def query_endpoint(request: QueryRequest):
    """POST /api/query: stub RAG CC:2022 [k=4 Qdrant sprint2]."""
    if not request.text.strip():  # Validazione input
        raise HTTPException(400, "Text required")

    logging.info(f"Query: {request.text[:50]}...")  # Log sessione

    # Stub: risposta fissa fino services/retriever [file:6]
    return QueryResponse(
        answer=f"Risposta per '{request.text[:100]}...' [CC:2022/CEM:2022]",
        sources=["CC:2022 §8.3", "CEM:2022 §4.2"],
        references="Refs MVP"
    )
