from __future__ import annotations

import hashlib
import mimetypes
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


@dataclass(slots=True)
class DocumentFingerprint:
    source_path: str
    filename: str
    source_sha256: str
    size_bytes: int
    mtime: float
    mime_type: Optional[str]
    extracted_text_hash: Optional[str]
    fingerprint_profile: str
    fingerprinted_at: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def guess_mime_type(path: Path) -> Optional[str]:
    mime_type, _ = mimetypes.guess_type(str(path))
    return mime_type


def build_document_fingerprint(
    source_path: Path,
    extracted_text: Optional[str] = None,
    fingerprint_profile: str = "v1_source_binary_plus_extracted_text",
) -> DocumentFingerprint:
    stat = source_path.stat()

    return DocumentFingerprint(
        source_path=str(source_path),
        filename=source_path.name,
        source_sha256=sha256_file(source_path),
        size_bytes=stat.st_size,
        mtime=stat.st_mtime,
        mime_type=guess_mime_type(source_path),
        extracted_text_hash=sha256_text(extracted_text) if extracted_text else None,
        fingerprint_profile=fingerprint_profile,
        fingerprinted_at=datetime.now(timezone.utc).isoformat(),
    )
