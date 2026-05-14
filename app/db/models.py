from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()

# DB SQLite locale del progetto.
DATABASE_URL = "sqlite:///./db/app.sqlite"

# Engine SQLAlchemy.
# check_same_thread=False serve con FastAPI + SQLite.
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)

# Factory delle sessioni DB.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# Tabella per memoria breve delle query utente.
class SessionQuery(Base):
    __tablename__ = "session_queries"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(36), index=True, nullable=False)
    query_text = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


# Crea le tabelle se non esistono.
Base.metadata.create_all(bind=engine)
