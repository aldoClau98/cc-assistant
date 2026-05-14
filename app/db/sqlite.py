from sqlalchemy.orm import Session

from app.db.models import SessionLocal, SessionQuery


def get_session_queries(db: Session, session_id: str, limit: int = 3):
    """Recupera le ultime query della stessa sessione."""
    return (
        db.query(SessionQuery)
        .filter(SessionQuery.session_id == session_id)
        .order_by(SessionQuery.created_at.desc())
        .limit(limit)
        .all()
    )


def save_query(db: Session, session_id: str, query_text: str, response: str):
    """Salva una query e la relativa risposta."""
    db_query = SessionQuery(
        session_id=session_id,
        query_text=query_text,
        response=response,
    )
    db.add(db_query)
    db.commit()
    db.refresh(db_query)
    return db_query


def get_db():
    """Dependency FastAPI per ottenere una sessione DB."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
