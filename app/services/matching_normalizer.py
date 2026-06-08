# app/services/matching_normalizer.py

from __future__ import annotations

import re
import unicodedata
from typing import List


# Stopwords piccole e mirate.
# Servono solo per ridurre rumore nel matching iniziale,
# non per fare NLP avanzato.
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into",
    "una", "uno", "un", "dei", "delle", "degli", "del", "della", "dello",
    "di", "da", "in", "con", "per", "su", "tra", "fra", "che", "il", "la",
    "gli", "le", "ed", "e", "to", "of", "on", "or", "is", "are",
}


def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def normalize_basic_text(text: str) -> str:
    """
    Normalizzazione leggera:
    - lowercase
    - rimozione accenti
    - uniforma apostrofi e dash
    - non fa pulizia pesante da ingestion
    """
    if not text:
        return ""

    text = text.replace("’", "'").replace("‘", "'").replace("`", "'")
    text = text.replace("–", "-").replace("—", "-")
    text = strip_accents(text.lower())

    # Alcuni separatori diventano spazio per facilitare il matching
    text = re.sub(r"[()\[\]{};,!?\"]", " ", text)
    text = normalize_whitespace(text)
    return text


def normalize_for_matching(text: str) -> str:
    """
    Normalizzazione usata in benchmark / retrieval lessicale leggero.
    È volutamente diversa dalla normalizzazione di ingestion.
    """
    text = normalize_basic_text(text)

    # Sistema casi semplici di hyphenation rimasta
    text = re.sub(r"\b([a-z]+)-\s+([a-z]+)\b", r"\1\2", text)

    # Mantiene caratteri utili per sigle e riferimenti
    text = re.sub(r"[^\w\s:/\-.]", " ", text)
    text = normalize_whitespace(text)
    return text


def tokenize(text: str) -> List[str]:
    text = normalize_for_matching(text)
    return re.findall(r"[a-z0-9:_\-/\.]+", text)


def semantic_tokens(text: str) -> List[str]:
    return [t for t in tokenize(text) if len(t) > 2 and t not in STOPWORDS]
