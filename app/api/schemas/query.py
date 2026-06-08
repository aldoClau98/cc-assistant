"""
Changelog
- 2026-06-08: revisione iniziale degli schemi query
- 2026-06-08: aggiunti vincoli minimi sui campi
- 2026-06-08: aggiunte descrizioni per chiarezza e manutenzione
"""

from typing import List, Optional

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """
    Modello di input per una richiesta utente verso l'assistente CC.

    Contiene il testo libero inviato dall'utente e, opzionalmente,
    un identificativo di sessione per mantenere continuità minima.
    """

    text: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="Domanda o testo incollato dall'utente.",
    )
    session_id: Optional[str] = Field(
        default=None,
        max_length=128,
        description="Identificativo opzionale della sessione.",
    )


class QueryResponse(BaseModel):
    """
    Modello di output restituito dall'endpoint di query.

    Contiene la risposta generata, le fonti principali e
    un eventuale riepilogo sintetico dei riferimenti.
    """

    answer: str = Field(
        ...,
        description="Risposta finale restituita dal sistema.",
    )
    sources: List[str] = Field(
        default_factory=list,
        description="Elenco sintetico delle fonti usate o candidate.",
    )
    references: Optional[str] = Field(
        default=None,
        description="Riferimenti testuali brevi da mostrare in output.",
    )
