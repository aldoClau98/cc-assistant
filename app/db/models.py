from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

Base = declarative_base()

DB_PATH = Path("./db/app.sqlite")
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def utcnow() -> datetime:
    return datetime.utcnow()


class SessionQuery(Base):
    __tablename__ = "session_queries"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(36), index=True, nullable=False)
    query_text = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class Document(Base):
    __tablename__ = "documents"

    document_id = Column(String(128), primary_key=True)
    source_path = Column(Text, nullable=False, unique=True, index=True)
    filename = Column(String(512), nullable=False)
    title = Column(Text, nullable=True)
    collection_name = Column(String(128), nullable=True, index=True)
    document_family = Column(String(128), nullable=True, index=True)
    source_type = Column(String(64), nullable=True, index=True)
    language = Column(String(32), nullable=True, default="en")
    status = Column(String(32), nullable=False, default="active", index=True)

    current_version_id = Column(
        String(128),
        ForeignKey("document_versions.version_id"),
        nullable=True,
    )

    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, nullable=False)
    last_seen_at = Column(DateTime, nullable=True)

    versions = relationship(
        "DocumentVersion",
        back_populates="document",
        foreign_keys="DocumentVersion.document_id",
        cascade="all, delete-orphan",
        order_by="DocumentVersion.created_at.desc()",
    )

    current_version = relationship(
        "DocumentVersion",
        foreign_keys=[current_version_id],
        post_update=True,
        uselist=False,
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "source_sha256",
            name="uq_document_versions_document_sha256",
        ),
    )

    version_id = Column(String(128), primary_key=True)
    document_id = Column(
        String(128),
        ForeignKey("documents.document_id"),
        nullable=False,
        index=True,
    )

    source_sha256 = Column(String(128), nullable=False, index=True)
    normalized_text_hash = Column(String(128), nullable=True, index=True)
    size_bytes = Column(Integer, nullable=True)
    mtime = Column(Float, nullable=True)
    mime_type = Column(String(128), nullable=True)
    loader_profile = Column(String(128), nullable=True)
    version_label = Column(String(128), nullable=True)

    ingestion_status = Column(
        String(32),
        nullable=False,
        default="discovered",
        index=True,
    )
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    document = relationship(
        "Document",
        back_populates="versions",
        foreign_keys=[document_id],
    )
