"""
DATABASE - SQLAlchemy models, one database shared by every user.

MULTI-USER MODEL (interview talking point: "row-level tenancy"):
Every table that holds someone's mail has a user_id column that is part of
its primary key, so two users can both have an email "msg_001" (the demo
mailbox does exactly that) without clashing.

Isolation is enforced in two layers:
1. Every query filters by user explicitly, through q(db, Model) below.
2. A safety net (_refuse_unscoped) raises if a request's session runs any
   query on a per-user table without a signed-in user, so a forgotten
   filter fails loudly instead of leaking another user's mail.

Works with SQLite locally and Postgres in production (DATABASE_URL).
"""

import os
from datetime import datetime
from pathlib import Path

from sqlalchemy import (Boolean, Column, DateTime, Float, Integer, LargeBinary, String, Table, Text,
                        create_engine, event, inspect)
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from sqlalchemy.sql import visitors


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./email_agent.db")
    # Hosted Postgres (Neon, Supabase, Render) hands out postgres:// URLs;
    # SQLAlchemy needs the driver named explicitly.
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DATABASE_URL = _database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
    pool_pre_ping=not IS_SQLITE,      # hosted Postgres closes idle connections
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ─── Users ────────────────────────────────────────────────────────────────────

class User(Base):
    """
    One person using Claro: a Google account, or a throwaway demo visitor.
    The Google OAuth token is stored encrypted (app/security.py), never in a file.
    """
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String, unique=True, index=True, nullable=True)   # None for demo visitors
    is_demo = Column(Boolean, default=False, nullable=False)
    token_encrypted = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    last_seen_at = Column(DateTime, default=datetime.utcnow)


class UserScoped:
    """Mixin for tables that hold one user's data. user_id is part of the primary key."""
    user_id = Column(Integer, primary_key=True, index=True)


# ─── Mail ─────────────────────────────────────────────────────────────────────

class EmailRecord(UserScoped, Base):
    __tablename__ = "emails"
    id = Column(String, primary_key=True)
    thread_id = Column(String, index=True)
    subject = Column(Text, default="No Subject")
    sender = Column(Text, default="Unknown")
    recipient = Column(Text, default="")
    date_str = Column(String, default="")
    snippet = Column(Text, default="")
    body = Column(Text, default="")
    fetched_at = Column(DateTime, default=datetime.utcnow)
    is_read = Column(Boolean, default=False)


class EmailClassification(UserScoped, Base):
    __tablename__ = "classifications"
    email_id = Column(String, primary_key=True)
    category = Column(String, default="Uncategorized")
    priority = Column(String, default="Medium")
    confidence = Column(Float, default=0.0)
    summary = Column(Text, default="")
    suggestion = Column(Text, default="")
    requires_reply = Column(Boolean, default=False)
    follow_up_needed = Column(Boolean, default=False)
    classified_at = Column(DateTime, default=datetime.utcnow)
    model_used = Column(String, default="openai/gpt-oss-20b")


class ClassificationFeedback(UserScoped, Base):
    """
    User corrections to AI classifications, fed back into the prompt as
    few-shot examples ("human-in-the-loop" learning without fine-tuning).
    Per user, so one person's labels never steer another person's inbox.
    """
    __tablename__ = "classification_feedback"
    id = Column(String, primary_key=True)
    email_id = Column(String, index=True)
    subject = Column(Text, default="")
    sender = Column(Text, default="")
    snippet = Column(Text, default="")
    original_category = Column(String, default="")
    corrected_category = Column(String, default="")
    original_priority = Column(String, default="")
    corrected_priority = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class DraftRecord(UserScoped, Base):
    __tablename__ = "drafts"
    id = Column(String, primary_key=True)
    email_id = Column(String, index=True)
    draft_text = Column(Text, default="")
    instructions = Column(Text, default="")
    was_sent = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


# ─── RAG (search over the user's mailbox) ─────────────────────────────────────

class SentEmailRecord(UserScoped, Base):
    """Emails the user sent. Indexed so reply drafts can reuse real facts and tone."""
    __tablename__ = "sent_emails"
    id = Column(String, primary_key=True)
    thread_id = Column(String, index=True)
    subject = Column(Text, default="")
    recipient = Column(Text, default="")
    date_str = Column(String, default="")
    body = Column(Text, default="")
    fetched_at = Column(DateTime, default=datetime.utcnow)


class EmailAttachment(UserScoped, Base):
    """Text extracted from a PDF attachment, one JSON list of page texts per file."""
    __tablename__ = "email_attachments"
    id = Column(String, primary_key=True)          # f"{email_id}:{filename}"
    email_id = Column(String, index=True)
    filename = Column(Text, default="")
    mime_type = Column(String, default="application/pdf")
    page_count = Column(Integer, default=0)
    size_bytes = Column(Integer, default=0)
    pages_json = Column(Text, default="[]")
    created_at = Column(DateTime, default=datetime.utcnow)


class RagChunk(UserScoped, Base):
    """
    One searchable piece of an email, a sent email or an attachment page.

    The embedding is stored as raw float32 bytes next to the text, so the
    whole index lives in the same database as the rest of the app - no
    separate vector database to run or pay for.
    """
    __tablename__ = "rag_chunks"
    id = Column(String, primary_key=True)
    email_id = Column(String, index=True)
    source_type = Column(String, default="email")   # email | sent | attachment
    attachment_name = Column(Text, default="")
    page = Column(Integer, default=0)
    text = Column(Text, default="")
    embedding = Column(LargeBinary)
    embedding_model = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class RagEvalRun(UserScoped, Base):
    """Results of one run of the retrieval test set, shown on the quality page."""
    __tablename__ = "rag_eval_runs"
    id = Column(String, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    results_json = Column(Text, default="{}")


SCOPED_MODELS = [EmailRecord, EmailClassification, ClassificationFeedback, DraftRecord,
                 SentEmailRecord, EmailAttachment, RagChunk, RagEvalRun]
_SCOPED_TABLE_NAMES = {m.__tablename__ for m in SCOPED_MODELS}


# ─── Per-user access helpers ──────────────────────────────────────────────────

def uid(db: Session) -> int:
    """The signed-in user of this request's session (set by app.auth.current_user)."""
    user_id = db.info.get("user_id")
    if user_id is None:
        raise PermissionError("No signed-in user for this database session.")
    return user_id


def q(db: Session, model, *columns):
    """db.query() limited to the signed-in user's rows: q(db, EmailRecord) or q(db, RagChunk, RagChunk.email_id)."""
    query = db.query(*columns) if columns else db.query(model)
    return query.filter(model.user_id == uid(db))


@event.listens_for(Session, "do_orm_execute")
def _refuse_unscoped(state):
    """Safety net: a session without a signed-in user may not touch per-user tables."""
    if state.is_column_load or state.is_relationship_load:
        return
    if state.execution_options.get("all_users") or state.session.info.get("all_users"):
        return
    if state.session.info.get("user_id") is not None:
        return
    if _touches_scoped_tables(state.statement):
        raise PermissionError("Query on per-user data without a signed-in user.")


def _touches_scoped_tables(statement) -> bool:
    """True if any table in the statement (subqueries and counts included) holds per-user data."""
    for element in visitors.iterate(statement, {"column_tables": True}):
        table = getattr(element, "table", None) if not isinstance(element, Table) else element
        if isinstance(table, Table) and table.name in _SCOPED_TABLE_NAMES:
            return True
    return False


@event.listens_for(Session, "before_flush")
def _stamp_user(session, _ctx, _instances):
    """New rows belong to the session's user unless set explicitly."""
    for obj in session.new:
        if isinstance(obj, UserScoped) and obj.user_id is None:
            obj.user_id = uid(session)


def delete_user_data(db: Session, user_id: int) -> None:
    """Remove every row a user owns, then the user. Used by 'Delete my data' and demo cleanup."""
    for model in SCOPED_MODELS:
        db.query(model).filter(model.user_id == user_id).execution_options(all_users=True) \
            .delete(synchronize_session=False)
    db.query(User).filter(User.id == user_id).delete(synchronize_session=False)


# ─── Schema setup ─────────────────────────────────────────────────────────────

# Columns added after a table first shipped. create_all() never alters an
# existing table, so older databases get them here.
_ADDED_COLUMNS = {"email_attachments": {"size_bytes": "INTEGER DEFAULT 0"}}


def _move_aside_single_user_sqlite() -> None:
    """
    Databases from the single-user version have no user_id columns. Their
    data can't be assigned to anyone safely, so on SQLite the old file is
    renamed (never deleted) and a fresh one is created.
    """
    inspector = inspect(engine)
    if not inspector.has_table("emails"):
        return
    if "user_id" in {c["name"] for c in inspector.get_columns("emails")}:
        return
    if not IS_SQLITE:
        raise RuntimeError(
            "This database was made by the single-user version of Claro. "
            "Point DATABASE_URL at a new, empty database."
        )
    path = Path(engine.url.database or "")
    if not path.is_absolute():
        path = Path.cwd() / path
    backup = path.with_name(path.stem + ".single-user-backup" + path.suffix)
    engine.dispose()
    os.replace(path, backup)
    print(f"[Startup] Old single-user database moved to {backup.name}; starting a fresh one.")


def _add_missing_columns() -> None:
    from sqlalchemy import text
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            if not inspector.has_table(table):
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def create_tables() -> None:
    _move_aside_single_user_sqlite()
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
