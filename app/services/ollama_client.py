from __future__ import annotations

import os
from typing import List, Dict

import requests

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
CHAT_MODEL = os.getenv("CHAT_MODEL", "novaforgeai/phi3:mini-optimized")


def generate_answer(prompt: str, system_prompt: str) -> str:
    response = requests.post(
        f"{OLLAMA_BASE_URL}/api/generate",
        json={
            "model": CHAT_MODEL,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
        },
        timeout=300,
    )
    response.raise_for_status()

    data = response.json()
    answer = data.get("response", "").strip()

    if not answer:
        raise RuntimeError("Ollama did not return a response")

    return answer


def build_rag_prompt(
    user_input: str,
    retrieved_chunks: List[Dict],
    memory_items: List[Dict[str, str]],
) -> str:
    memory_block = "\n\n".join(
        [
            f"Utente: {item['user']}\nAssistente: {item['assistant']}"
            for item in memory_items
        ]
    ).strip()

    context_block = "\n\n".join(
        [
            (
                f"[Fonte: {chunk.get('title')} | chunk_id: {chunk.get('chunk_id')}]\n"
                f"{chunk.get('text', '')}"
            )
            for chunk in retrieved_chunks
        ]
    ).strip()

    return f"""
CRONOLOGIA RECENTE:
{memory_block if memory_block else "Nessuna cronologia recente."}

CONTESTO RECUPERATO:
{context_block if context_block else "Nessun contesto recuperato."}

RICHIESTA UTENTE:
{user_input}

ISTRUZIONI:
- Rispondi sempre in italiano.
- Rispondi come assistente valutatore operativo Common Criteria.
- Usa solo il contesto recuperato se sufficiente.
- Se il contesto non basta, dichiaralo esplicitamente.
- Quando possibile, cita riferimenti nel formato tipo: CC:2022 §8.3.
- Non inventare contenuti non presenti nel contesto.
""".strip()
