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

from app import limits
from app.auth import current_user
from app.database import EmailAttachment, EmailRecord, RagChunk, SentEmailRecord, User, get_db, q
from app.gmail_service import GmailAuthError
from app.rag.answer import answer_question
from app.rag.embeddings import get_embedder, get_reranker
from app.rag.evaluation import latest_run, question_file, run_evaluation, save_run
from app.rag.index import reindex_all, sync_mailbox

router = APIRouter(prefix="/rag", tags=["rag"], dependencies=[Depends(current_user)])


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    email_id: Optional[str] = None     # limit the search to one email and its attachments


@router.get("/status")
def status(db: Session = Depends(get_db), user: User = Depends(current_user)):
    reranker = get_reranker()
    return {
        "mode": "demo" if user.is_demo else "gmail",
        "emails_indexed": q(db, RagChunk, RagChunk.email_id).filter(RagChunk.source_type == "email").distinct().count(),
        "sent_indexed": q(db, SentEmailRecord).count(),
        "attachments": q(db, EmailAttachment).count(),
        "chunks": q(db, RagChunk).count(),
        "embedder": get_embedder().name,
        "reranker": reranker.name if reranker else None,
        "llm_available": bool(os.environ.get("GROQ_API_KEY")),
    }


@router.post("/sync")
def sync(
    max_inbox: int = Query(default=100, ge=1, le=500),
    max_sent: int = Query(default=50, ge=0, le=300),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    limits.check(f"sync:{user.id}", 6, 3600, "Sync was run many times this hour. Try again later.")
    try:
        return sync_mailbox(db, user, max_inbox=max_inbox, max_sent=max_sent)
    except GmailAuthError:
        raise
    except Exception as e:
        print(f"[RAG] Sync failed: {type(e).__name__}: {e}")
        raise HTTPException(status_code=502, detail=f"Sync failed ({type(e).__name__}).")


@router.post("/reindex")
def reindex(db: Session = Depends(get_db)):
    return {"chunks": reindex_all(db)}


@router.post("/ask")
def ask(payload: AskRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    limits.llm_call(user.id)
    return answer_question(db, payload.question.strip(), email_id=payload.email_id)


@router.get("/attachments/{email_id}")
def attachments(email_id: str, db: Session = Depends(get_db)):
    rows = q(db, EmailAttachment).filter(EmailAttachment.email_id == email_id).all()
    indexed = {
        r[0] for r in q(db, RagChunk, RagChunk.attachment_name)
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
    user: User = Depends(current_user),
):
    # The test questions describe the demo mailbox; on a real inbox they'd be meaningless.
    if not user.is_demo:
        raise HTTPException(status_code=400, detail="The test set runs on the demo mailbox. "
                                                    "Use 'Try the demo' to run it.")
    if with_answers and not os.environ.get("GROQ_API_KEY"):
        with_answers = False
    limits.check(f"eval:{user.id}", 5, 3600, "The test set was run several times this hour. Try again later.")
    path = question_file(True)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"No question set at {path.name}")
    if q(db, EmailRecord).count() == 0:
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
