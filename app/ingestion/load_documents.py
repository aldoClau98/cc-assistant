"""
load_documents.py

Loader multi-documento ricorsivo per il corpus CC assistant.

Obiettivi:
- cercare i documenti ricorsivamente a partire da data/;
- escludere data/processed/ dagli input;
- costruire un manifest JSON con un record per ogni file rilevante;
- calcolare fingerprint e metadata base per ogni file;
- distinguere tra documenti testuali primari e sorgenti strutturali/supporto.

Nota:
- questa versione non è più single-document Part 1;
- il loader è corpus-wide e prepara il terreno per normalizzazione,
  versioning e ingestione incrementale.
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None


INPUT_ROOT = Path("data")
OUTPUT_FILE = Path("data/processed/documents/loaded_documents.json")

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".xml",
    ".dtd",
    ".txt",
    ".md",
    ".html",
    ".json",
}

EXCLUDED_DIR_NAMES = {
    "processed",
    "__pycache__",
}

TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".html",
    ".json",
    ".xml",
    ".dtd",
}

PDF_PART_TITLE_MAP = {
    "CC2022PART1R1.pdf": "CC:2022 Part 1 - Introduction and general model",
    "CC2022PART2R1.pdf": "CC:2022 Part 2 - Security functional components",
    "CC2022PART3R1.pdf": "CC:2022 Part 3 - Security assurance components",
    "CC2022PART4R1.pdf": "CC:2022 Part 4 - Evaluation methods and activities",
    "CC2022PART5R1.pdf": "CC:2022 Part 5 - Supporting components and catalogues",
    "CEM2022R1.pdf": "CEM 2022 - Common Evaluation Methodology",
}


def normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def compute_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def guess_mime_type(file_path: Path) -> str:
    mime_type, _ = mimetypes.guess_type(str(file_path))
    return mime_type or "application/octet-stream"


def build_document_fingerprint(file_path: Path) -> Dict[str, Any]:
    stat = file_path.stat()
    return {
        "source_sha256": compute_sha256(file_path),
        "source_size_bytes": stat.st_size,
        "source_mtime": stat.st_mtime,
        "source_mime_type": guess_mime_type(file_path),
    }


def is_excluded_path(path: Path) -> bool:
    return any(part in EXCLUDED_DIR_NAMES for part in path.parts)


def iter_source_files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if is_excluded_path(path):
            continue
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        yield path


def extract_text_from_pdf(pdf_path: Path) -> str:
    if PdfReader is None:
        raise RuntimeError("pypdf is not available in the current environment.")

    reader = PdfReader(str(pdf_path))
    parts = []

    for page in reader.pages:
        page_text = page.extract_text() or ""
        if page_text.strip():
            parts.append(page_text)

    return normalize_whitespace("\n\n".join(parts))


def extract_text_from_text_file(file_path: Path) -> str:
    text = file_path.read_text(encoding="utf-8", errors="ignore")
    return normalize_whitespace(text)


def strip_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def extract_xml_metadata(xml_path: Path) -> Dict[str, Any]:
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        return {
            "xml_root_tag": strip_tag(root.tag),
            "xml_attributes": dict(root.attrib),
            "xml_top_level_children": len(list(root)),
            "xml_parse_ok": True,
        }
    except Exception as exc:
        return {
            "xml_root_tag": None,
            "xml_attributes": {},
            "xml_top_level_children": None,
            "xml_parse_ok": False,
            "xml_parse_error": str(exc),
        }


def extract_dtd_metadata(dtd_path: Path) -> Dict[str, Any]:
    try:
        dtd_text = dtd_path.read_text(encoding="utf-8", errors="ignore")
        element_names = re.findall(r"<!ELEMENT\s+([A-Za-z0-9_-]+)", dtd_text)
        attlist_names = re.findall(r"<!ATTLIST\s+([A-Za-z0-9_-]+)", dtd_text)
        root_name = element_names[0] if element_names else None
        return {
            "dtd_root_name": root_name,
            "dtd_declared_element_count": len(set(element_names)),
            "dtd_declared_attlist_count": len(set(attlist_names)),
            "dtd_parse_ok": True,
        }
    except Exception as exc:
        return {
            "dtd_root_name": None,
            "dtd_declared_element_count": 0,
            "dtd_declared_attlist_count": 0,
            "dtd_parse_ok": False,
            "dtd_parse_error": str(exc),
        }


def classify_collection(file_path: Path) -> str:
    normalized_parts = [part.lower() for part in file_path.parts]

    if "cc_2022" in normalized_parts:
        return "cc_2022"
    if "cem_2022" in normalized_parts:
        return "cem_2022"
    if "transition" in normalized_parts:
        return "transition"
    if "errata" in normalized_parts:
        return "errata"

    return "generic"


def classify_document_family(file_path: Path) -> str:
    name = file_path.name.lower()

    if "part1" in name:
        return "cc_2022_part1"
    if "part2" in name:
        return "cc_2022_part2"
    if "part3" in name:
        return "cc_2022_part3"
    if "part4" in name:
        return "cc_2022_part4"
    if "part5" in name:
        return "cc_2022_part5"
    if "cem" in name:
        return "cem_2022"
    if file_path.suffix.lower() == ".xml":
        return "cc_2022_xml"
    if file_path.suffix.lower() == ".dtd":
        return "cc_2022_dtd"

    return classify_collection(file_path)


def classify_source_role(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    name = file_path.name.lower()

    if suffix == ".pdf":
        return "primary_text"
    if suffix == ".xml":
        return "structured_source"
    if suffix == ".dtd":
        return "schema_support"
    if "errata" in name or "interpretation" in name:
        return "interpretation_support"
    if "transition" in name or "policy" in name:
        return "policy_support"

    return "supporting_text"


def build_doc_id(file_path: Path, collection: str) -> str:
    relative_path = file_path.as_posix()
    return f"{collection}:{relative_path}"


def build_title(file_path: Path) -> str:
    if file_path.name in PDF_PART_TITLE_MAP:
        return PDF_PART_TITLE_MAP[file_path.name]

    stem = file_path.stem.replace("_", " ").replace("-", " ").strip()
    return stem


def maybe_extract_text(file_path: Path) -> str:
    suffix = file_path.suffix.lower()

    if suffix == ".pdf":
        return extract_text_from_pdf(file_path)

    if suffix in TEXT_EXTENSIONS:
        return extract_text_from_text_file(file_path)

    return ""


def build_record(file_path: Path) -> Dict[str, Any]:
    collection = classify_collection(file_path)
    document_family = classify_document_family(file_path)
    source_role = classify_source_role(file_path)
    fingerprint = build_document_fingerprint(file_path)
    text = maybe_extract_text(file_path)

    metadata: Dict[str, Any] = {
        "filename": file_path.name,
        "loader_profile": "v2_recursive_corpus_manifest",
        "source_role": source_role,
        "character_count": len(text),
        "relative_path_from_data": str(file_path.relative_to(INPUT_ROOT)),
        "extracted_text_hash": hashlib.sha256(text.encode("utf-8")).hexdigest() if text else None,
    }

    if file_path.suffix.lower() == ".xml":
        metadata.update(extract_xml_metadata(file_path))

    if file_path.suffix.lower() == ".dtd":
        metadata.update(extract_dtd_metadata(file_path))

    record = {
        "doc_id": build_doc_id(file_path, collection),
        "title": build_title(file_path),
        "display_title": build_title(file_path),
        "collection": collection,
        "document_family": document_family,
        "source_type": file_path.suffix.lower().lstrip("."),
        "source_path": str(file_path),
        "text": text,
        "metadata": metadata,
    }

    record.update(fingerprint)
    return record


def main() -> None:
    if not INPUT_ROOT.exists():
        raise FileNotFoundError(f"Missing input root: {INPUT_ROOT}")

    source_files = sorted(iter_source_files(INPUT_ROOT))
    documents = [build_record(path) for path in source_files]

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        json.dumps(documents, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Loaded {len(documents)} document(s) into {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
