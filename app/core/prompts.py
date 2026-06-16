"""
app/core/prompts.py

Changelog
- 2026-06-12: aggiunto SYSTEM_PROMPT più sintetico per ridurre il carico su Ollama
- 2026-06-12: fissato limite a 2 chunk nel prompt applicativo
- 2026-06-12: aggiunta troncatura difensiva del testo dei chunk
- 2026-06-12: rimossa dal prompt la memoria conversazionale effettiva, mantenendo compatibilità della firma
- 2026-06-12: introdotte istruzioni esplicite per risposta breve di 4-6 righe
- 2026-06-12: introdotto formato di risposta più vincolato per ridurre deriva semantica
- 2026-06-12: aggiunte regole grounded per evitare dettagli non supportati dal contesto
"""

from __future__ import annotations

from typing import Dict, List


SYSTEM_PROMPT = """
Sei un assistente valutatore operativo specializzato in Common Criteria 2022.

Regole generali:
- Rispondi sempre in italiano.
- Usa solo le informazioni presenti nel contesto recuperato.
- Non inventare dettagli, definizioni, riferimenti, sezioni o spiegazioni non supportate dal contesto.
- Se il contesto è insufficiente, rispondi esplicitamente: "Contesto insufficiente per rispondere in modo affidabile."
- Mantieni uno stile tecnico, sobrio e diretto.
- Non usare introduzioni inutili.
- Non usare elenchi puntati, salvo stretta necessità.
- Non ripetere la domanda.
- Non aggiungere premesse del tipo "secondo il contesto fornito" se non servono davvero.

Formato obbligatorio:
- Produci una risposta breve di 2-4 frasi.
- Chiudi con una sola riga finale nel formato: "Fonte: <title o chunk_id>".
- Non aggiungere altre sezioni finali oltre a "Fonte:".
""".strip()

MAX_CHUNKS = 2
MAX_CHUNK_CHARS = 700


def _truncate(text: str, limit: int) -> str:
    """
    Tronca il contenuto dei chunk per ridurre il carico su Ollama.

    Il taglio è deliberatamente più aggressivo rispetto alla baseline
    precedente, perché nei test il costo principale è l'inferenza locale
    sul contesto e non la logica Python di orchestrazione.
    """
    value = (text or "").strip()
    if len(value) <= limit:
        return value
    return value[:limit].rstrip() + " ..."


def _format_context_block(chunks: List[Dict]) -> str:
    """
    Costruisce un blocco contesto compatto e leggibile per il modello.

    Ogni chunk mantiene title e chunk_id perché servono sia come ancora
    semantica sia come possibile riferimento finale nella risposta.
    """
    return "\n\n".join(
        (
            f"[Fonte: {chunk.get('title', 'Fonte sconosciuta')} | "
            f"chunk_id: {chunk.get('chunk_id', 'N/A')}]\n"
            f"{_truncate(chunk.get('text', ''), MAX_CHUNK_CHARS)}"
        )
        for chunk in chunks
    ).strip()


def build_rag_prompt(
    user_input: str,
    retrieved_chunks: List[Dict],
    memory_items: List[Dict[str, str]] | None = None,
) -> str:
    """
    Costruisce un prompt RAG più vincolante e più orientato alla fedeltà.

    Responsabilità del prompt:
    - delimitare il comportamento del modello;
    - imporre un formato di output prevedibile;
    - ridurre il rischio di risposta 'creativa' non ancorata ai chunk.

    La memoria resta fuori dal prompt in questa fase per non aumentare
    la latenza e per non contaminare il grounding sui documenti.
    """
    chunks = (retrieved_chunks or [])[:MAX_CHUNKS]
    context_block = _format_context_block(chunks)

    return f"""
CONTESTO:
{context_block if context_block else "Nessun contesto recuperato."}

DOMANDA:
{user_input}

ISTRUZIONI OPERATIVE:
- Rispondi usando solo il contesto sopra.
- Se il contesto non consente una risposta affidabile, scrivi esattamente:
  "Contesto insufficiente per rispondere in modo affidabile."
- Non estendere la risposta con nozioni generali non presenti nel contesto.
- Mantieni la risposta in 2-4 frasi totali.
- L'ultima riga deve essere nel formato:
  Fonte: <title o chunk_id>
""".strip()
