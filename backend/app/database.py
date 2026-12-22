from datetime import datetime
from sqlalchemy import create_engine, Column, String, Text, DateTime, Float, Boolean, Integer, LargeBinary
from sqlalchemy.orm import declarative_base, sessionmaker, Session
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./email_agent.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class EmailRecord(Base):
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

class EmailClassification(Base):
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
    model_used = Column(String, default="llama-3.1-8b-instant")

class ClassificationFeedback(Base):
    """
    Stores user corrections to AI classifications.

    WHY THIS MATTERS (interview talking point):
    Instead of retraining a model, we capture human corrections and feed
    them back into the prompt as few-shot examples ("active learning" /
    "human-in-the-loop" pattern). This is how production LLM systems
    actually improve over time without fine-tuning - cheaper, faster,
    and fully explainable.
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


class DraftRecord(Base):
    __tablename__ = "drafts"
    id = Column(String, primary_key=True)
    email_id = Column(String, index=True)
    draft_text = Column(Text, default="")
    instructions = Column(Text, default="")
    was_sent = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

# ─── RAG (Retrieval-Augmented Generation) tables ──────────────────────────────
# Kept in their own tables so an existing email_agent.db keeps working:
# create_all() adds new tables but never alters existing ones.

class SentEmailRecord(Base):
    """Emails the user sent. Indexed so reply drafts can reuse real facts and tone."""
    __tablename__ = "sent_emails"
    id = Column(String, primary_key=True)
    thread_id = Column(String, index=True)
    subject = Column(Text, default="")
    recipient = Column(Text, default="")
    date_str = Column(String, default="")
    body = Column(Text, default="")
    fetched_at = Column(DateTime, default=datetime.utcnow)


class EmailAttachment(Base):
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


class RagChunk(Base):
    """
    One searchable piece of an email, a sent email or an attachment page.

    The embedding is stored as raw float32 bytes next to the text, so the
    whole index lives in the same SQLite file as the rest of the app - no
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


class RagEvalRun(Base):
    """Results of one run of the retrieval test set, shown on the quality page."""
    __tablename__ = "rag_eval_runs"
    id = Column(String, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    results_json = Column(Text, default="{}")


# Columns added after a table first shipped. create_all() never alters an
# existing table, so older local databases get them here.
_ADDED_COLUMNS = {"email_attachments": {"size_bytes": "INTEGER DEFAULT 0"}}


def _add_missing_columns():
    from sqlalchemy import inspect, text
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            if not inspector.has_table(table):
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def create_tables():
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
