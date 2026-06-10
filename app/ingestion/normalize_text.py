"""
app/ingestion/normalize_text.py

Versione 4 - normalizzazione specifica per CC:2022 Part 1

Obiettivo:
- ottenere un testo normalizzato adatto al retrieval di base;
- eliminare front matter e residui di indice prima del corpo normativo;
- preservare la struttura del documento utile al chunking.

Changelog v4:
- mantenuta normalizzazione mirata al documento CC2022 Part 1;
- resi robusti i path tramite PROJECT_ROOT;
- preservata la gerarchia minima utile al chunker;
- mantenuti metadata semplici ma utili per tracciabilità e debug.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INPUT_FILE = PROJECT_ROOT / "data" / "processed" / "documents" / "loaded_documents.json"
OUTPUT_FILE = PROJECT_ROOT / "data" / "processed" / "normalized" / "normalized_documents.json"

TARGET_TITLES = {
    "CC2022PART1R1",
    "CC:2022 Part 1 - Introduction and general model",
}

TARGET_FILENAMES = {
    "CC2022PART1R1.PDF",
}


def normalize_line_endings(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def fix_hyphenation(text: str) -> str:
    return re.sub(r"([A-Za-z0-9])-\n([A-Za-z0-9])", r"\1\2", text)


def remove_page_markers(text: str) -> str:
    patterns = [
        r"Page\s+[ivxlcdm\d]+\s+of\s+\d+",
        r"Page\s+\d+\s+of\s+\d+",
    ]

    for pattern in patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)

    return text


def remove_repetitive_headers_and_footers(text: str) -> str:
    lines = text.split("\n")
    cleaned: List[str] = []

    header_patterns = [
        r"^\s*November\s+2022\s+CC:2022.*$",
        r"^\s*CC:2022\s+November\s+2022.*$",
        r"^\s*Contents\s*$",
        r"^\s*Foreword\s*$",
        r"^\s*Legal notice\s*$",
    ]

    for line in lines:
        stripped = line.strip()

        if not stripped:
            cleaned.append("")
            continue

        if re.fullmatch(r"[ivxlcdm\d]+", stripped, flags=re.IGNORECASE):
            continue

        if any(re.match(pattern, stripped, flags=re.IGNORECASE) for pattern in header_patterns):
            continue

        cleaned.append(line)

    return "\n".join(cleaned)


def remove_toc_like_lines(text: str) -> str:
    lines = text.split("\n")
    cleaned: List[str] = []

    for line in lines:
        stripped = line.strip()

        if re.search(r"\.{5,}", stripped):
            continue

        cleaned.append(line)

    return "\n".join(cleaned)


def repair_common_spacing_artifacts(text: str) -> str:
    replacements = {
        "PP -Configuration": "PP-Configuration",
        "PP -Module": "PP-Module",
        "R evision": "Revision",
        "Methodolog y": "Methodology",
        "Organizati on": "Organization",
        "comp onents": "components",
        "administr ative": "administrative",
        "appropri ate": "appropriate",
        "modiﬁed": "modified",
        "e valuation": "evaluation",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    text = re.sub(r"\s+([,.;:])", r"\1", text)
    text = re.sub(r"[ \t]{2,}", " ", text)

    return text


def cut_to_real_body_start(text: str) -> str:
    anchor_patterns = [
        r"\n1\s+Scope\s*\n",
        r"^1\s+Scope\s*$",
    ]

    for pattern in anchor_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
        if match:
            return text[match.start():].strip()

    return text.strip()


def normalize_inline_spacing(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" +\n", "\n", text)
    text = re.sub(r"\n +", "\n", text)
    return text


def collapse_excessive_newlines(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def normalize_text_content(text: str) -> str:
    text = normalize_line_endings(text)
    text = fix_hyphenation(text)
    text = remove_page_markers(text)
    text = remove_repetitive_headers_and_footers(text)
    text = remove_toc_like_lines(text)
    text = repair_common_spacing_artifacts(text)
    text = cut_to_real_body_start(text)
    text = normalize_inline_spacing(text)
    text = collapse_excessive_newlines(text)
    return text


def detect_start_anchor(normalized_text: str) -> str:
    if normalized_text.startswith("1 Scope"):
        return "1 Scope"
    return "unknown"


def enrich_document_metadata(doc: Dict[str, Any], normalized_text: str) -> Dict[str, Any]:
    enriched = dict(doc)
    enriched["text"] = normalized_text

    metadata = dict(enriched.get("metadata", {}))
    metadata["character_count"] = len(normalized_text)
    metadata["paragraph_count"] = len([p for p in normalized_text.split("\n\n") if p.strip()])
    metadata["normalization_profile"] = "v4_part1_single_document"
    metadata["start_anchor"] = detect_start_anchor(normalized_text)

    enriched["metadata"] = metadata
    return enriched


def filter_target_documents(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    filtered = []

    for doc in documents:
        title = str(doc.get("title", "")).strip()
        filename = str(doc.get("filename", "")).strip().upper()

        if title in TARGET_TITLES or filename in TARGET_FILENAMES:
            filtered.append(doc)

    return filtered


def main() -> None:
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Missing input file: {INPUT_FILE}")

    loaded_documents = json.loads(INPUT_FILE.read_text(encoding="utf-8"))
    target_documents = filter_target_documents(loaded_documents)

    if not target_documents:
        raise ValueError("No target CC Part 1 document found in loaded documents.")

    normalized_documents = []

    for doc in target_documents:
        normalized_text = normalize_text_content(doc.get("text", ""))
        enriched_doc = enrich_document_metadata(doc, normalized_text)
        normalized_documents.append(enriched_doc)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        json.dumps(normalized_documents, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Normalized {len(normalized_documents)} document(s) into {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
