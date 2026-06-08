"""
app/ingestion/normalize_text.py

Versione 3 - normalizzazione specifica per CC:2022 Part 1

Obiettivo:
- ottenere un testo normalizzato adatto al retrieval di base su un solo documento;
- eliminare TOC/front matter residue prima dell'inizio reale del corpo normativo;
- preservare la gerarchia delle sezioni e delle definizioni, che servirà al chunker.

Principio guida:
- meno "pulizia generica";
- più regole mirate al documento CC2022PART1R1.pdf.

Changelog v3:
- aggiunto taglio esplicito del preambolo fino a "1 Scope";
- aggiunta rimozione di blocchi TOC iniziali residui;
- aggiunta normalizzazione prudente di trattini e parole spaziate male;
- preservate le intestazioni numerate principali;
- arricchiti metadata con start_anchor e normalization_profile.
"""

from __future__ import annotations

from pathlib import Path
import json
import re
from typing import Dict, Any, List

INPUT_FILE = Path("data/processed/documents/loaded_documents.json")
OUTPUT_FILE = Path("data/processed/normalized/normalized_documents.json")

TARGET_DOC_TITLE = "CC:2022 Part 1 - Introduction and general model"


def normalize_line_endings(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def fix_hyphenation(text: str) -> str:
    """
    Unisce parole spezzate a fine riga:
    exam-
    ple -> example
    """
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
    cleaned = []

    header_patterns = [
        r"^\s*November\s+2022\s+CC:2022.*$",
        r"^\s*CC:2022\s+November\s+2022.*$",
        r"^\s*Contents\s*$",
        r"^\s*Foreword\s*$",
        r"^\s*Legal notice\s*$",
        r"^\s*Introduction\s*$",
        r"^\s*Scope\s*$",
        r"^\s*Normative references\s*$",
        r"^\s*Terms and definitions\s*$",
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
    """
    Rimuove righe tipiche dell'indice.
    Qui siamo intenzionalmente conservativi: il vero filtro forte è il taglio fino a 1 Scope.
    """
    lines = text.split("\n")
    cleaned = []

    for line in lines:
        stripped = line.strip()

        if re.search(r"\.{5,}", stripped):
            continue

        if re.match(r"^\d+(\.\d+)+\s+.+$", stripped) and len(stripped) < 120:
            # Pattern frequente di TOC tipo "7.3.2 Security Functional Requirements"
            # Lo rimuoviamo solo nella fase pre-anchor; dopo il taglio a 1 Scope questo caso
            # diventa molto meno pericoloso.
            cleaned.append(line)
            continue

        cleaned.append(line)

    return "\n".join(cleaned)


def repair_common_spacing_artifacts(text: str) -> str:
    """
    Correzioni leggere e ad alta confidenza.
    Evitiamo sostituzioni troppo creative.
    """
    replacements = {
        "PP -Configuration": "PP-Configuration",
        "PP -Module": "PP-Module",
        "non-exclusive": "non-exclusive",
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

    # Riduce spazi anomali prima della punteggiatura.
    text = re.sub(r"\s+([,.;:])", r"\1", text)

    # Riduce doppi spazi interni.
    text = re.sub(r"[ \t]{2,}", " ", text)

    return text


def cut_to_real_body_start(text: str) -> str:
    """
    Regola chiave v3:
    il corpo utile per il benchmark deve partire dalla prima sezione reale: "1 Scope".
    """
    anchor_patterns = [
        r"\n1\s+Scope\s*\n",
        r"\nCommon Criteria for Information Technology Security\s+Evaluation\s+—\s+Part 1: Introduction and general model\s*\n1\s+Scope\s*\n",
    ]

    for pattern in anchor_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            start_idx = match.start()
            return text[start_idx:].strip()

    # fallback prudente: se non troviamo 1 Scope, restituiamo il testo pulito.
    return text.strip()


def normalize_inline_spacing(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" +\n", "\n", text)
    text = re.sub(r"\n +", "\n", text)
    return text


def collapse_excessive_newlines(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_text(text: str) -> str:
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
    if normalized_text.startswith("Common Criteria for Information Technology Security"):
        return "Document title + 1 Scope"
    return "unknown"


def enrich_document_metadata(doc: Dict[str, Any], normalized_text: str) -> Dict[str, Any]:
    enriched = dict(doc)
    enriched["text"] = normalized_text

    metadata = dict(enriched.get("metadata", {}))
    metadata["character_count"] = len(normalized_text)
    metadata["paragraph_count"] = len([p for p in normalized_text.split("\n\n") if p.strip()])
    metadata["normalization_profile"] = "v3_part1_single_document"
    metadata["start_anchor"] = detect_start_anchor(normalized_text)

    enriched["metadata"] = metadata
    return enriched


def filter_target_documents(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    In v3 ci aspettiamo già un solo documento, ma manteniamo un guard rail ulteriore.
    """
    filtered = []

    for doc in documents:
        title = doc.get("title", "")
        filename = doc.get("metadata", {}).get("filename", "")

        if title == TARGET_DOC_TITLE or filename.upper() == "CC2022PART1R1.PDF":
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
        normalized = normalize_text(doc.get("text", ""))
        enriched_doc = enrich_document_metadata(doc, normalized)
        normalized_documents.append(enriched_doc)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        json.dumps(normalized_documents, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Normalized {len(normalized_documents)} document(s) into {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
