"""
INDEXING - keep the rag_chunks table in step with the stored emails.

Flow for one email:
  delete its old chunks -> chunk body (+ PDF pages) -> embed -> insert.
Re-indexing is idempotent, so it is safe to call after every sync.
"""

import json
from typing import Dict, List, Optional

import numpy as np
from sqlalchemy.orm import Session

from app.database import EmailAttachment, EmailRecord, RagChunk, SentEmailRecord, User, q, uid
from app.rag.chunking import Chunk, chunk_attachment, chunk_email
from app.rag.embeddings import get_embedder

# Per user, bumped on every change so the retriever knows to reload that user's cache.
_index_versions: Dict[int, int] = {}


def index_version(db: Session) -> int:
    return _index_versions.get(uid(db), 0)


def _bump(db: Session):
    user_id = uid(db)
    _index_versions[user_id] = _index_versions.get(user_id, 0) + 1


def _store_chunks(db: Session, chunks: List[Chunk]) -> int:
    if not chunks:
        return 0
    embedder = get_embedder()
    vectors = embedder.embed_documents([c.text for c in chunks])
    for chunk, vec in zip(chunks, vectors):
        db.merge(RagChunk(
            user_id=uid(db),
            id=chunk.chunk_id,
            email_id=chunk.email_id,
            source_type=chunk.source_type,
            attachment_name=chunk.attachment_name,
            page=chunk.page,
            text=chunk.text,
            embedding=np.asarray(vec, dtype=np.float32).tobytes(),
            embedding_model=embedder.name,
        ))
    return len(chunks)


def _attachments_for(db: Session, email_id: str) -> List[Dict]:
    rows = q(db, EmailAttachment).filter(EmailAttachment.email_id == email_id).all()
    return [{"filename": r.filename, "pages": json.loads(r.pages_json or "[]")} for r in rows]


def index_email(db: Session, record: EmailRecord) -> int:
    """(Re)index one received email and its stored PDF attachments."""
    q(db, RagChunk).filter(RagChunk.email_id == record.id).delete(synchronize_session=False)
    chunks = chunk_email(record.id, record.subject or "", record.sender or "",
                         record.recipient or "", record.date_str or "", record.body or record.snippet or "")
    for att in _attachments_for(db, record.id):
        chunks += chunk_attachment(record.id, record.subject or "", record.sender or "",
                                   att["filename"], att["pages"])
    n = _store_chunks(db, chunks)
    _bump(db)
    return n


def index_sent_email(db: Session, record: SentEmailRecord) -> int:
    q(db, RagChunk).filter(RagChunk.email_id == record.id).delete(synchronize_session=False)
    chunks = chunk_email(record.id, record.subject or "", "me", record.recipient or "",
                         record.date_str or "", record.body or "", source_type="sent")
    n = _store_chunks(db, chunks)
    _bump(db)
    return n


def index_missing(db: Session) -> int:
    """Index any stored email that has no chunks yet. Cheap to call often."""
    indexed_ids = {row[0] for row in q(db, RagChunk, RagChunk.email_id).distinct().all()}
    total = 0
    for record in q(db, EmailRecord).all():
        if record.id not in indexed_ids:
            total += index_email(db, record)
    for record in q(db, SentEmailRecord).all():
        if record.id not in indexed_ids:
            total += index_sent_email(db, record)
    if total:
        db.commit()
    return total


def ensure_current_model(db: Session) -> bool:
    """If chunks were embedded by a different model, re-embed everything. Returns True if it did."""
    name = get_embedder().name
    stale = q(db, RagChunk).filter(RagChunk.embedding_model != name).first()
    if stale is None:
        return False
    reindex_all(db)
    return True


def reindex_all(db: Session) -> int:
    q(db, RagChunk).delete(synchronize_session=False)
    db.commit()
    total = 0
    for record in q(db, EmailRecord).all():
        total += index_email(db, record)
    for record in q(db, SentEmailRecord).all():
        total += index_sent_email(db, record)
    db.commit()
    return total


def save_attachments(db: Session, email_id: str, attachments: List[Dict]) -> None:
    for att in attachments or []:
        pages = att.get("pages") or []
        db.merge(EmailAttachment(
            user_id=uid(db),
            id=f"{email_id}:{att['filename']}",
            email_id=email_id,
            filename=att["filename"],
            page_count=len(pages),
            size_bytes=int(att.get("size_bytes") or 0),
            pages_json=json.dumps(pages),
        ))


def upsert_email(db: Session, data: Dict) -> EmailRecord:
    record = q(db, EmailRecord).filter(EmailRecord.id == data["id"]).first()
    if record is None:
        record = EmailRecord(user_id=uid(db), id=data["id"])
        db.add(record)
    record.thread_id = data.get("threadId", "")
    record.subject = data.get("subject", "")
    record.sender = data.get("sender", "")
    record.recipient = data.get("recipient", "")
    record.date_str = data.get("date", "")
    record.snippet = data.get("snippet", "")
    record.body = data.get("body", "")
    return record


def upsert_sent(db: Session, data: Dict) -> SentEmailRecord:
    record = q(db, SentEmailRecord).filter(SentEmailRecord.id == data["id"]).first()
    if record is None:
        record = SentEmailRecord(user_id=uid(db), id=data["id"])
        db.add(record)
    record.thread_id = data.get("threadId", "")
    record.subject = data.get("subject", "")
    record.recipient = data.get("recipient", "")
    record.date_str = data.get("date", "")
    record.body = data.get("body", "")
    return record


def sync_mailbox(db: Session, user: User, max_inbox: int = 100, max_sent: int = 50) -> Dict:
    """
    Pull more mail into the database and index it.

    Real Gmail: the latest `max_inbox` inbox emails and `max_sent` sent
    emails, with the text of their PDF attachments.
    Demo mode: the built-in fictional mailbox in demo_data.py.
    """
    from app.gmail_service import fetch_messages_for_index

    demo = user.is_demo
    if demo:
        from app.demo_data import DEMO_ATTACHMENTS, DEMO_SENT_EMAILS, demo_inbox_emails
        inbox = [dict(e, attachments=DEMO_ATTACHMENTS.get(e["id"], [])) for e in demo_inbox_emails()]
        sent = DEMO_SENT_EMAILS
    else:
        inbox = fetch_messages_for_index(db, user, "label:INBOX", max_inbox)
        sent = fetch_messages_for_index(db, user, "label:SENT", max_sent)

    for data in inbox:
        record = upsert_email(db, data)
        db.flush()
        save_attachments(db, record.id, data.get("attachments", []))
        db.flush()
        index_email(db, record)
    for data in sent:
        record = upsert_sent(db, data)
        db.flush()
        index_sent_email(db, record)
    db.commit()

    return {
        "mode": "demo" if demo else "gmail",
        "inbox_emails": len(inbox),
        "sent_emails": len(sent),
        "attachments": sum(len(d.get("attachments", [])) for d in inbox),
        "chunks": q(db, RagChunk).count(),
    }
