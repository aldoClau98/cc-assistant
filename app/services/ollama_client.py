from __future__ import annotations

import os

import requests

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
CHAT_MODEL = os.getenv("CHAT_MODEL", "llama3.2:latest")
OLLAMA_TIMEOUT_SECONDS = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "300"))


def _safe_response_text(response: requests.Response) -> str:
    try:
        return response.text.strip()
    except Exception:
        return "<response body non disponibile>"


def generate_answer(prompt: str, system_prompt: str) -> str:
    payload = {
        "model": CHAT_MODEL,
        "prompt": prompt,
        "system": system_prompt,
        "stream": False,
    }

    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json=payload,
            timeout=OLLAMA_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"Errore di connessione verso Ollama: {exc}") from exc

    if response.status_code >= 400:
        raise RuntimeError(
            f"Ollama ha restituito HTTP {response.status_code} sul modello "
            f"'{CHAT_MODEL}'. Body: {_safe_response_text(response)}"
        )

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError(
            f"Ollama ha restituito una risposta non JSON valida: {_safe_response_text(response)}"
        ) from exc

    answer = (data.get("response") or "").strip()
    if not answer:
        raise RuntimeError(
            f"Ollama non ha restituito testo utile. Payload risposta: {data}"
        )

    return answer
