# app/services/synonym_expander.py

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Set

from app.services.matching_normalizer import normalize_for_matching, semantic_tokens


DEFAULT_SYNONYMS_PATH = Path("data/gold/bilingual_synonyms_part1.json")


def load_synonyms(path: Path = DEFAULT_SYNONYMS_PATH) -> Dict[str, List[str]]:
    if not path.exists():
        raise FileNotFoundError(f"Missing synonyms file: {path}")

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Synonyms file must contain a JSON object")

    return data


def build_variant_to_canonical_map(synonyms: Dict[str, List[str]]) -> Dict[str, str]:
    """
    Crea la mappa variante -> termine canonico.
    Esempio:
    'pp' -> 'protection profile'
    'profilo di protezione' -> 'protection profile'
    """
    mapping: Dict[str, str] = {}

    for canonical, variants in synonyms.items():
        canonical_norm = normalize_for_matching(canonical)
        mapping[canonical_norm] = canonical_norm

        for variant in variants:
            variant_norm = normalize_for_matching(variant)
            mapping[variant_norm] = canonical_norm

    return mapping


def replace_equivalent_terms(text: str, synonyms: Dict[str, List[str]]) -> str:
    """
    Sostituisce varianti e traduzioni con la forma canonica.
    Utile per benchmark e retrieval base.
    """
    text_norm = normalize_for_matching(text)
    variant_to_canonical = build_variant_to_canonical_map(synonyms)

    all_forms = sorted(variant_to_canonical.keys(), key=len, reverse=True)

    for form in all_forms:
        canonical = variant_to_canonical[form]
        pattern = r"\b" + re.escape(form) + r"\b"
        text_norm = re.sub(pattern, canonical, text_norm)

    return text_norm


def expand_query_terms(query: str, synonyms: Dict[str, List[str]]) -> List[str]:
    """
    Espande una query con termini equivalenti bilingui.
    Non modifica la query originale: produce una lista di termini utili.
    """
    query_norm = normalize_for_matching(query)
    query_terms = set(semantic_tokens(query_norm))

    expanded: Set[str] = set(query_terms)

    for canonical, variants in synonyms.items():
        canonical_norm = normalize_for_matching(canonical)
        canonical_tokens = set(semantic_tokens(canonical_norm))

        if canonical_norm in query_norm or canonical_tokens.intersection(query_terms):
            expanded.add(canonical_norm)
            for variant in variants:
                expanded.add(normalize_for_matching(variant))

    return sorted(t for t in expanded if t)
