from pydantic import BaseModel #Modelli condivisi
from typing import Optional, List

# INPUT: Query utente CC/ST (da UI textarea) [file:4]
class QueryRequest(BaseModel):
    text: str  # Domanda o testo incollato
    session_id: Optional[str] = None  # Memoria SQLite 2-3 domande

# OUTPUT: Risposta + fonti per UI/reviewer [file:6]
class QueryResponse(BaseModel):
    answer: str  # Testo risposta (da LLM stub ora)
    sources: List[str]  # Chunk Qdrant k=4
    references: Optional[str] = None  # "CC:2022 §8.3"
