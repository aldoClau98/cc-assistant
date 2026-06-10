"""
app/ingestion/load_documents.py

Versione 4 - loader finale coerente con normalize_text.py

Obiettivo:
- produrre un solo documento primario per CC:2022 Part 1;
- mantenere XML come sorgente strutturale di riferimento;
- mantenere DTD come schema di supporto e controllo minimo;
- usare il PDF Part 1 come sorgente testuale per la pipeline attuale;
- restare compatibile con normalize_text.py senza ulteriori modifiche.

Principio guida:
- in questa fase della pipeline vogliamo stabilità e coerenza end-to-end;
- normalize_text.py è progettato per un solo documento target;
- quindi load_documents.py deve emettere un solo record principale compatibile.

Changelog v4:
- rimosso il caricamento granulare di centinaia di record XML;
- mantenuto il controllo di presenza di XML e DTD;
- mantenuta estrazione di metadata minimi da DTD e XML;
- adottato pypdf come parser PDF coerente con requirements.txt;
- reso il PDF Part 1 il record principale emesso in output;
- allineato titolo e metadati alle attese di normalize_text.py.
"""

from __future__ import annotations

from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET
from typing import Dict, Any, Optional

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None


INPUT_DIR = Path("data/raw/cc_2022")
OUTPUT_FILE = Path("data/processed/documents/loaded_documents.json")

TARGET_XML_FILE = "cc_2022.xml"
TARGET_DTD_FILE = "cc_2022.dtd"
TARGET_PDF_FILE = "CC2022PART1R1.pdf"
TARGET_DOC_TITLE = "CC:2022 Part 1 - Introduction and general model"


def normalize_whitespace(text: str) -> str:
    """
    Riduce whitespace anomalo preservando i ritorni a capo principali.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def strip_tag(tag: str) -> str:
    """
    Rimuove eventuali namespace XML dal tag.
    """
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def validate_input_dir(input_dir: Path) -> None:
    """
    Verifica che la directory di input esista.
    """
    if not input_dir.exists():
        raise FileNotFoundError(f"Missing input directory: {input_dir}")


def validate_required_source_files(input_dir: Path) -> tuple[Path, Path, Path]:
    """
    Verifica la presenza dei file richiesti per questa pipeline finale.
    """
    xml_path = input_dir / TARGET_XML_FILE
    dtd_path = input_dir / TARGET_DTD_FILE
    pdf_path = input_dir / TARGET_PDF_FILE

    if not xml_path.exists():
        raise FileNotFoundError(f"Missing XML source file: {xml_path}")

    if not dtd_path.exists():
        raise FileNotFoundError(f"Missing DTD source file: {dtd_path}")

    if not pdf_path.exists():
        raise FileNotFoundError(f"Missing PDF source file: {pdf_path}")

    return xml_path, dtd_path, pdf_path


def parse_dtd_metadata(dtd_path: Path) -> Dict[str, Any]:
    """
    Legge il DTD e ricava metadati strutturali minimi.
    """
    dtd_text = dtd_path.read_text(encoding="utf-8")

    element_names = re.findall(r"<!ELEMENT\s+([A-Za-z0-9_-]+)\s+", dtd_text)
    attlist_names = re.findall(r"<!ATTLIST\s+([A-Za-z0-9_-]+)\s+", dtd_text)

    root_name = "cc" if re.search(r"<!ELEMENT\s+cc\s+\(", dtd_text) else None

    required_attributes_by_tag: Dict[str, list[str]] = {}

    attlist_blocks = re.findall(
        r"<!ATTLIST\s+([A-Za-z0-9_-]+)\s+(.*?)>",
        dtd_text,
        flags=re.DOTALL,
    )

    for tag_name, block in attlist_blocks:
        normalized_block = re.sub(r"\s+", " ", block).strip()
        required_names = re.findall(
            r"\b([A-Za-z0-9_-]+)\b\s+(?:CDATA|ID|IDREF|\([^)]+\))\s+#REQUIRED",
            normalized_block,
        )
        required_attributes_by_tag[tag_name] = sorted(set(required_names))

    return {
        "dtd_path": str(dtd_path),
        "root_name": root_name,
        "declared_element_count": len(set(element_names)),
        "declared_attlist_count": len(set(attlist_names)),
        "required_attributes_by_tag": required_attributes_by_tag,
    }


def extract_xml_doctype_info(xml_path: Path) -> Dict[str, Any]:
    """
    Estrae informazioni semplici dalla dichiarazione DOCTYPE dell'XML.
    """
    xml_head = xml_path.read_text(encoding="utf-8")[:4000]

    doctype_match = re.search(
        r'<!DOCTYPE\s+([A-Za-z0-9_-]+)\s+SYSTEM\s+"?([^">]+)"?>',
        xml_head,
        flags=re.IGNORECASE,
    )

    if not doctype_match:
        return {
            "doctype_present": False,
            "doctype_root": None,
            "doctype_system_id": None,
        }

    return {
        "doctype_present": True,
        "doctype_root": doctype_match.group(1),
        "doctype_system_id": doctype_match.group(2),
    }


def extract_xml_root_metadata(xml_path: Path) -> Dict[str, Any]:
    """
    Legge l'XML e restituisce metadati minimi del root.
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()

    return {
        "root_tag": strip_tag(root.tag),
        "cc_version": root.attrib.get("version"),
        "cc_revision": root.attrib.get("revision"),
    }


def validate_xml_dtd_consistency(
    xml_root_metadata: Dict[str, Any],
    dtd_metadata: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Controllo minimo di coerenza XML vs DTD sul nodo root.
    """
    root_tag = xml_root_metadata.get("root_tag")
    expected_root = dtd_metadata.get("root_name")
    root_required_attributes = dtd_metadata.get("required_attributes_by_tag", {}).get("cc", [])

    issues = []

    if expected_root and root_tag != expected_root:
        issues.append(f"Root tag mismatch: expected '{expected_root}', found '{root_tag}'")

    for attr_name in root_required_attributes:
        if not xml_root_metadata.get(f"cc_{attr_name}", xml_root_metadata.get(attr_name)):
            if attr_name == "version" and not xml_root_metadata.get("cc_version"):
                issues.append("Missing required XML root attribute: version")
            if attr_name == "revision" and not xml_root_metadata.get("cc_revision"):
                issues.append("Missing required XML root attribute: revision")

    return {
        "is_minimally_consistent": len(issues) == 0,
        "issues": issues,
    }


def extract_text_from_pdf(pdf_path: Path) -> str:
    """
    Estrae testo lineare da PDF usando pypdf.
    """
    if PdfReader is None:
        raise RuntimeError("pypdf is not available in the current environment.")

    reader = PdfReader(str(pdf_path))
    parts = []

    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            parts.append(page_text)

    return normalize_whitespace("\n\n".join(parts))


def find_xml_node_by_id(root: ET.Element, xml_id: str) -> Optional[ET.Element]:
    """
    Cerca un nodo XML per attributo id.
    """
    for element in root.iter():
        if element.attrib.get("id") == xml_id:
            return element
    return None


def extract_part1_xml_context(xml_path: Path) -> Dict[str, Any]:
    """
    Estrae un piccolo contesto strutturale da XML relativo a Part 1.
    In questa versione finale teniamo il contesto leggero.
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()

    scope_node = find_xml_node_by_id(root, "scope")
    terms_node = find_xml_node_by_id(root, "terms")

    return {
        "part1_scope_found": scope_node is not None,
        "part1_terms_found": terms_node is not None,
        "xml_top_level_children": len(list(root)),
    }


def make_primary_pdf_record(
    pdf_path: Path,
    xml_path: Path,
    dtd_path: Path,
) -> Dict[str, Any]:
    """
    Costruisce il record unico principale compatibile con normalize_text.py.
    """
    dtd_metadata = parse_dtd_metadata(dtd_path)
    doctype_info = extract_xml_doctype_info(xml_path)
    xml_root_metadata = extract_xml_root_metadata(xml_path)
    xml_dtd_checks = validate_xml_dtd_consistency(xml_root_metadata, dtd_metadata)
    xml_context = extract_part1_xml_context(xml_path)

    if not xml_dtd_checks["is_minimally_consistent"]:
        issue_text = "; ".join(xml_dtd_checks["issues"])
        raise ValueError(f"XML failed minimal DTD-aware checks: {issue_text}")

    text = extract_text_from_pdf(pdf_path)

    return {
        "doc_id": "cc_2022:CC2022PART1R1.pdf",
        "title": TARGET_DOC_TITLE,
        "display_title": TARGET_DOC_TITLE,
        "collection": "cc_2022",
        "source_type": "pdf",
        "source_path": str(pdf_path),
        "document_family": "cc_2022",
        "text": text,
        "metadata": {
            "filename": pdf_path.name,
            "loader_profile": "v4_pdf_primary_xml_dtd_guarded",
            "is_structured_source": False,
            "source_priority": "primary_runtime_text",
            "pdf_parser": "pypdf",
            "character_count": len(text),
            "xml_reference_path": str(xml_path),
            "dtd_path": str(dtd_path),
            "doctype_present": doctype_info.get("doctype_present"),
            "doctype_root": doctype_info.get("doctype_root"),
            "doctype_system_id": doctype_info.get("doctype_system_id"),
            "xml_root_tag": xml_root_metadata.get("root_tag"),
            "cc_version": xml_root_metadata.get("cc_version"),
            "cc_revision": xml_root_metadata.get("cc_revision"),
            "xml_dtd_minimal_consistency": xml_dtd_checks.get("is_minimally_consistent"),
            "dtd_root_name": dtd_metadata.get("root_name"),
            "dtd_declared_element_count": dtd_metadata.get("declared_element_count"),
            "dtd_declared_attlist_count": dtd_metadata.get("declared_attlist_count"),
            "part1_scope_found_in_xml": xml_context.get("part1_scope_found"),
            "part1_terms_found_in_xml": xml_context.get("part1_terms_found"),
            "xml_top_level_children": xml_context.get("xml_top_level_children"),
        },
    }


def main() -> None:
    validate_input_dir(INPUT_DIR)
    xml_path, dtd_path, pdf_path = validate_required_source_files(INPUT_DIR)

    primary_record = make_primary_pdf_record(
        pdf_path=pdf_path,
        xml_path=xml_path,
        dtd_path=dtd_path,
    )

    documents = [primary_record]

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        json.dumps(documents, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Loaded {len(documents)} document(s) into {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
