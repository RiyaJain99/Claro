"""
RAG ROUTES - search and question answering over the user's mailbox.

- GET  /rag/status              what is indexed and which models are active
- POST /rag/sync                pull more mail (inbox, sent, PDF attachments) and index it
- POST /rag/reindex             rebuild the whole index (e.g. after changing model)
- POST /rag/ask                 answer a question with cited sources
- GET  /rag/attachments/{id}    attachments of one email and whether they are searchable
- POST /rag/eval/run            run the test question set
- GET  /rag/eval/latest         results of the last run
"""

import json
import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import EmailAttachment, EmailRecord, RagChunk, SentEmailRecord, get_db
from app.gmail_service import is_demo_mode
from app.rag.answer import answer_question
from app.rag.embeddings import get_embedder, get_reranker
from app.rag.evaluation import latest_run, question_file, run_evaluation, save_run
from app.rag.index import reindex_all, sync_mailbox
from app.routes.emails import check_auth

router = APIRouter(prefix="/rag", tags=["rag"], dependencies=[Depends(check_auth)])


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    email_id: Optional[str] = None     # limit the search to one email and its attachments


@router.get("/status")
def status(db: Session = Depends(get_db)):
    reranker = get_reranker()
    return {
        "mode": "demo" if is_demo_mode() else "gmail",
        "emails_indexed": db.query(RagChunk.email_id).filter(RagChunk.source_type == "email").distinct().count(),
        "sent_indexed": db.query(SentEmailRecord).count(),
        "attachments": db.query(EmailAttachment).count(),
        "chunks": db.query(RagChunk).count(),
        "embedder": get_embedder().name,
        "reranker": reranker.name if reranker else None,
        "llm_available": bool(os.environ.get("GROQ_API_KEY")),
    }


@router.post("/sync")
def sync(
    max_inbox: int = Query(default=100, ge=1, le=500),
    max_sent: int = Query(default=50, ge=0, le=300),
    db: Session = Depends(get_db),
):
    try:
        return sync_mailbox(db, max_inbox=max_inbox, max_sent=max_sent)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Sync failed: {e}")


@router.post("/reindex")
def reindex(db: Session = Depends(get_db)):
    return {"chunks": reindex_all(db)}


@router.post("/ask")
def ask(payload: AskRequest, db: Session = Depends(get_db)):
    return answer_question(db, payload.question.strip(), email_id=payload.email_id)


@router.get("/attachments/{email_id}")
def attachments(email_id: str, db: Session = Depends(get_db)):
    rows = db.query(EmailAttachment).filter(EmailAttachment.email_id == email_id).all()
    indexed = {
        r[0] for r in db.query(RagChunk.attachment_name)
        .filter(RagChunk.email_id == email_id, RagChunk.source_type == "attachment").distinct().all()
    }
    return [
        {"filename": r.filename, "pages": r.page_count, "size_bytes": r.size_bytes or 0,
         "searchable": r.filename in indexed}
        for r in rows
    ]


@router.post("/eval/run")
def eval_run(
    with_answers: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    demo = is_demo_mode()
    path = question_file(demo)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"No question set at {path.name}")
    if db.query(EmailRecord).count() == 0:
        raise HTTPException(status_code=400, detail="Nothing indexed yet. Run Sync for search first.")
    questions = json.loads(path.read_text())
    results = run_evaluation(db, questions, with_answers=with_answers,
                             pause_seconds=1.0 if with_answers else 0.0)
    results["question_set"] = path.name
    save_run(db, results)
    return results


@router.get("/eval/latest")
def eval_latest(db: Session = Depends(get_db)):
    return latest_run(db) or {}
