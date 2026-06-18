from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy.orm import Session

from app.db.models import (
    Base,
    DB_PATH,
    Document,
    DocumentVersion,
    SessionLocal,
    SessionQuery,
    engine,
)


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ----------------------------
# SessionQuery helpers
# ----------------------------

def get_session_queries(db: Session, session_id: str, limit: int = 3):
    return (
        db.query(SessionQuery)
        .filter(SessionQuery.session_id == session_id)
        .order_by(SessionQuery.created_at.desc())
        .limit(limit)
        .all()
    )


def save_query(db: Session, session_id: str, query_text: str, response: str):
    db_query = SessionQuery(
        session_id=session_id,
        query_text=query_text,
        response=response,
    )
    db.add(db_query)
    db.commit()
    db.refresh(db_query)
    return db_query


# ----------------------------
# Document helpers
# ----------------------------

def get_document_by_id(db: Session, document_id: str) -> Optional[Document]:
    return (
        db.query(Document)
        .filter(Document.document_id == document_id)
        .first()
    )


def get_document_by_source_path(db: Session, source_path: str) -> Optional[Document]:
    return (
        db.query(Document)
        .filter(Document.source_path == source_path)
        .first()
    )


def create_document(
    db: Session,
    *,
    document_id: str,
    source_path: str,
    filename: str,
    title: Optional[str] = None,
    collection_name: Optional[str] = None,
    document_family: Optional[str] = None,
    source_type: Optional[str] = None,
    language: Optional[str] = "en",
    status: str = "active",
) -> Document:
    now = datetime.utcnow()
    document = Document(
        document_id=document_id,
        source_path=source_path,
        filename=filename,
        title=title,
        collection_name=collection_name,
        document_family=document_family,
        source_type=source_type,
        language=language,
        status=status,
        created_at=now,
        updated_at=now,
        last_seen_at=now,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def get_or_create_document(
    db: Session,
    *,
    document_id: str,
    source_path: str,
    filename: str,
    title: Optional[str] = None,
    collection_name: Optional[str] = None,
    document_family: Optional[str] = None,
    source_type: Optional[str] = None,
    language: Optional[str] = "en",
    status: str = "active",
) -> Document:
    existing = get_document_by_source_path(db, source_path)
    if existing:
        return existing
    return create_document(
        db,
        document_id=document_id,
        source_path=source_path,
        filename=filename,
        title=title,
        collection_name=collection_name,
        document_family=document_family,
        source_type=source_type,
        language=language,
        status=status,
    )


def touch_document_seen(db: Session, document: Document) -> Document:
    now = datetime.utcnow()
    document.last_seen_at = now
    document.updated_at = now
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def update_document_status(db: Session, document: Document, status: str) -> Document:
    document.status = status
    document.updated_at = datetime.utcnow()
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


# ----------------------------
# DocumentVersion helpers
# ----------------------------

def get_document_version_by_sha256(
    db: Session,
    document_id: str,
    source_sha256: str,
) -> Optional[DocumentVersion]:
    return (
        db.query(DocumentVersion)
        .filter(DocumentVersion.document_id == document_id)
        .filter(DocumentVersion.source_sha256 == source_sha256)
        .first()
    )


def create_document_version(
    db: Session,
    *,
    version_id: str,
    document_id: str,
    source_sha256: str,
    normalized_text_hash: Optional[str] = None,
    size_bytes: Optional[int] = None,
    mtime: Optional[float] = None,
    mime_type: Optional[str] = None,
    loader_profile: Optional[str] = None,
    version_label: Optional[str] = None,
    ingestion_status: str = "discovered",
    error_message: Optional[str] = None,
) -> DocumentVersion:
    version = DocumentVersion(
        version_id=version_id,
        document_id=document_id,
        source_sha256=source_sha256,
        normalized_text_hash=normalized_text_hash,
        size_bytes=size_bytes,
        mtime=mtime,
        mime_type=mime_type,
        loader_profile=loader_profile,
        version_label=version_label,
        ingestion_status=ingestion_status,
        error_message=error_message,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def set_current_version(
    db: Session,
    document: Document,
    version: DocumentVersion,
) -> Document:
    document.current_version_id = version.version_id
    document.updated_at = datetime.utcnow()
    document.last_seen_at = datetime.utcnow()
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def list_document_versions(db: Session, document_id: str):
    return (
        db.query(DocumentVersion)
        .filter(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.created_at.desc())
        .all()
    )
