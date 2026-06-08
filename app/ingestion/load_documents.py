"""
app/ingestion/load_documents.py

Versione 3 - single-document mode per CC:2022 Part 1

Obiettivo:
- limitare il corpus iniziale a un solo documento, CC2022PART1R1.pdf;
- mantenere metadati forti e coerenti per retrieval e benchmark;
- semplificare la pipeline per rendere il debug più rapido e affidabile.

Perché questa versione è utile:
- riduce il perimetro del sistema a un solo documento ad alto valore concettuale;
- evita che la qualità della pipeline venga confusa da problemi distribuiti su più PDF;
- rende più facile verificare se normalizzazione e chunking funzionano davvero.

Changelog v3:
- aggiunto filtro esplicito per caricare solo CC2022PART1R1.pdf;
- mantenuti i metadati documentali utili introdotti nella v2;
- aggiunti metadata per modalità corpus: corpus_mode, benchmark_scope, is_primary_document;
- lasciata struttura del loader semplice e stabile, senza generalizzazioni premature.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Dict, Any
import json
import re

from pypdf import PdfReader

RAW_ROOT = Path("data/raw")
OUTPUT_FILE = Path("data/processed/documents/loaded_documents.json")

TARGET_FILENAME = "CC2022PART1R1.pdf"

CC_PART_TITLES = {
    1: "Introduction and general model",
    2: "Security functional components",
    3: "Security assurance components",
    4: "Framework for the specification of evaluation methods and activities",
    5: "Pre-defined packages of security requirements",
}


@dataclass
class LoadedDocument:
    doc_id: str
    source_path: str
    title: str
    collection: str
    source_type: str
    text: str
    metadata: Dict[str, Any]


def infer_source_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return "pdf"
    if suffix in {".txt", ".md"}:
        return "text"
    return "unknown"


def read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_pdf_text(path: Path) -> str:
    reader = PdfReader(str(path))
    pages = []

    for page in reader.pages:
        page_text = page.extract_text() or ""
        pages.append(page_text)

    return "\n\n".join(pages).strip()


def parse_common_criteria_filename(filename: str) -> Dict[str, Any]:
    stem = Path(filename).stem.upper()

    result: Dict[str, Any] = {
        "document_family": None,
        "document_code": None,
        "part_number": None,
        "revision": None,
        "display_title": None,
    }

    cc_match = re.fullmatch(r"CC(?P<year>\d{4})PART(?P<part>\d)(?P<rev>R\d+)?", stem)
    if cc_match:
        part_number = int(cc_match.group("part"))
        revision = cc_match.group("rev")
        title_suffix = CC_PART_TITLES.get(part_number, f"Part {part_number}")

        result.update(
            {
                "document_family": "CC",
                "document_code": f"CC:{cc_match.group('year')}",
                "part_number": part_number,
                "revision": revision,
                "display_title": f"CC:{cc_match.group('year')} Part {part_number} - {title_suffix}",
            }
        )
        return result

    return result


def infer_generic_title(path: Path) -> str:
    name = path.stem.replace("_", " ").replace("-", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name.title()


def infer_title_and_metadata(path: Path) -> Dict[str, Any]:
    parsed = parse_common_criteria_filename(path.name)

    if parsed["display_title"]:
        title = parsed["display_title"]
    else:
        title = infer_generic_title(path)

    parsed["title"] = title
    return parsed


def build_doc_id(relative_path: Path) -> str:
    return str(relative_path).replace("/", "__")


def load_single_document(path: Path) -> LoadedDocument:
    source_type = infer_source_type(path)
    relative_path = path.relative_to(RAW_ROOT)
    collection = relative_path.parts[0] if len(relative_path.parts) > 1 else "unknown"

    inferred = infer_title_and_metadata(path)
    title = inferred["title"]

    if source_type == "pdf":
        text = extract_pdf_text(path)
    elif source_type == "text":
        text = read_text_file(path)
    else:
        text = ""

    doc_id = build_doc_id(relative_path)

    metadata = {
        "doc_id": doc_id,
        "title": title,
        "display_title": inferred.get("display_title") or title,
        "collection": collection,
        "filename": path.name,
        "source_path": str(path),
        "source_type": source_type,
        "document_family": inferred.get("document_family"),
        "document_code": inferred.get("document_code"),
        "part_number": inferred.get("part_number"),
        "revision": inferred.get("revision"),
        "corpus_mode": "single_document",
        "benchmark_scope": "CC:2022 Part 1 only",
        "is_primary_document": True,
    }

    return LoadedDocument(
        doc_id=doc_id,
        source_path=str(path),
        title=title,
        collection=collection,
        source_type=source_type,
        text=text,
        metadata=metadata,
    )


def discover_documents(root: Path = RAW_ROOT) -> List[Path]:
    """
    Versione v3: carichiamo solo il documento target.
    Questo rende più affidabile il ciclo di debug della pipeline iniziale.
    """
    matches = []

    for path in root.rglob(TARGET_FILENAME):
        if path.is_file():
            matches.append(path)

    return sorted(matches)


def save_documents(documents: List[LoadedDocument], output_file: Path = OUTPUT_FILE) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(doc) for doc in documents]
    output_file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    paths = discover_documents()

    if not paths:
        raise FileNotFoundError(
            f"Target document not found under {RAW_ROOT}: {TARGET_FILENAME}"
        )

    documents = [load_single_document(path) for path in paths]
    save_documents(documents, OUTPUT_FILE)
    print(f"Loaded {len(documents)} document(s) into {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
