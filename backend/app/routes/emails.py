"""
EMAIL ROUTES — REST API endpoints for email operations.

ARCHITECTURE PATTERN: Repository Pattern (simplified)
Instead of calling the database directly from routes, we use helper functions.
This keeps routes thin and testable — a key interview talking point.

ENDPOINT DESIGN:
- GET  /emails              — list emails (fetches from Gmail if empty, else returns cache)
- GET  /emails/{id}         — get single email by ID
- POST /emails/classify     — classify a single email, save result to DB
- POST /emails/bulk-classify — classify all unanalyzed emails (async-style)
- POST /emails/draft-reply  — generate AI reply draft, save to DB
- POST /emails/create-draft — push draft to Gmail drafts folder
- POST /emails/send         — send email via Gmail API
- GET  /emails/analytics    — return aggregated stats from DB

INTERVIEW QUESTION: "What's the difference between GET and POST here?"
ANSWER: GET is idempotent — calling it 10 times has the same effect as calling it once.
POST modifies state (creates a classification record, triggers an AI call).
Using the right HTTP verbs is part of RESTful API design.
"""

import re
import time
import uuid
from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import limits
from app.ai import classify_email, generate_reply_draft
from app.auth import current_user
from app.database import (
    EmailRecord, EmailClassification, DraftRecord, ClassificationFeedback, SentEmailRecord,
    User, get_db, q,
)
from app.gmail_service import GmailAuthError, create_gmail_draft, get_latest_emails, send_gmail_reply

# Every route needs a signed-in user; current_user also limits the request's
# database session to that user's rows.
router = APIRouter(prefix="/emails", tags=["emails"], dependencies=[Depends(current_user)])

# Auto-send never replies to these, whatever the AI says about the email.
NO_AUTO_SEND_CATEGORIES = {"Spam", "Promotions", "Newsletter", "Social"}


# ─── Request / Response Schemas ───────────────────────────────────────────────
# Pydantic models validate incoming JSON automatically.
# If a field is wrong type or missing, FastAPI returns a 422 error instantly —
# no manual validation code needed. This is one of FastAPI's biggest advantages.

class ClassifyRequest(BaseModel):
    subject: str
    sender: str
    snippet: str = ""
    body: str
    email_id: Optional[str] = None   # If provided, saves result to DB


class FeedbackRequest(BaseModel):
    email_id: str
    subject: str
    sender: str
    snippet: str = ""
    original_category: str
    corrected_category: str
    original_priority: str = ""
    corrected_priority: str = ""


class DraftReplyRequest(BaseModel):
    subject: str
    sender: str
    body: str
    email_id: Optional[str] = None
    instructions: Optional[str] = Field(default=None, max_length=1000)
    # True when the draft may be sent without review (auto-send). Such drafts
    # are written from this email alone, never from the user's other emails.
    auto: bool = False


class SendEmailRequest(BaseModel):
    to_email: str = Field(max_length=320)
    subject: str = Field(max_length=500)
    body_text: str = Field(max_length=20000)
    thread_id: Optional[str] = None
    auto: bool = False        # sent by auto-send rather than by the user's click


# ─── Routes ───────────────────────────────────────────────────────────────────

@router.get("")
def list_emails(
    max_results: int = Query(default=15, ge=1, le=50),
    refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """
    Fetch emails — returns DB cache first, fetches from Gmail if cache is empty or refresh=True.
    
    CACHING STRATEGY:
    On first load: fetch from Gmail API → save to DB → return to frontend
    On subsequent loads: return from DB (fast, no API quota used)
    When refresh=true: re-fetch from Gmail, upsert into DB
    
    This is called "cache-aside" pattern — used by Redis, Memcached, etc.
    """
    # Check DB cache first
    if not refresh:
        cached = q(db, EmailRecord).order_by(
            EmailRecord.fetched_at.desc()
        ).limit(max_results).all()

        if cached:
            # Attach classification data to each email
            return _serialize_emails_with_classifications(cached, db)

    # Cache miss or refresh — fetch from Gmail API (GmailAuthError -> 401, see main.py)
    raw_emails = get_latest_emails(db, user, max_results=max_results)

    # Upsert emails into DB (update if exists, insert if new)
    changed: List[EmailRecord] = []
    for email_data in raw_emails:
        existing = q(db, EmailRecord).filter(
            EmailRecord.id == email_data["id"]
        ).first()

        if not existing:
            record = EmailRecord(
                id=email_data["id"],
                thread_id=email_data.get("threadId", ""),
                subject=email_data.get("subject", ""),
                sender=email_data.get("sender", ""),
                recipient=email_data.get("recipient", ""),
                date_str=email_data.get("date", ""),
                snippet=email_data.get("snippet", ""),
                body=email_data.get("body", ""),
            )
            db.add(record)
        else:
            # Refresh what Claro shows, in case Gmail (or Claro's parsing) changed it
            body_changed = False
            for field, key in (("snippet", "snippet"), ("body", "body"), ("sender", "sender")):
                new_value = email_data.get(key)
                if new_value and getattr(existing, field) != new_value:
                    setattr(existing, field, new_value)
                    body_changed = body_changed or field in ("body", "sender")
            if body_changed:
                changed.append(existing)

    db.commit()

    # Keep the search index in step with the inbox (only new emails are embedded).
    # In demo mode, also load the demo sent mail and PDFs the first time, so
    # Ask Inbox and attachment questions work without a manual sync.
    try:
        from app.rag.index import index_missing, sync_mailbox
        if user.is_demo and q(db, SentEmailRecord).count() == 0:
            sync_mailbox(db, user)
        if changed:
            from app.rag.index import index_email
            for record in changed:          # re-embed emails whose text changed
                index_email(db, record)
            db.commit()
        index_missing(db)
    except Exception as e:
        print(f"[RAG] Indexing skipped: {type(e).__name__}: {e}")

    # Fetch the freshly saved records
    saved = q(db, EmailRecord).order_by(
        EmailRecord.fetched_at.desc()
    ).limit(max_results).all()

    return _serialize_emails_with_classifications(saved, db)


@router.get("/analytics")
def get_analytics(db: Session = Depends(get_db)):
    """
    Return aggregated stats for the dashboard.
    
    INTERVIEW QUESTION: "How would you optimize this for 1 million emails?"
    ANSWER: Add database indexes on category + priority columns,
    use GROUP BY in SQL instead of Python loops (let the DB do the math),
    and cache the result in Redis with a 5-minute TTL.
    """
    total_emails = q(db, EmailRecord).count()
    total_classified = q(db, EmailClassification).count()
    total_drafts = q(db, DraftRecord).count()

    # Category distribution
    classifications = q(db, EmailClassification).all()
    category_counts: dict = {}
    priority_counts = {"High": 0, "Medium": 0, "Low": 0}
    requires_reply_count = 0
    follow_up_count = 0
    confidence_sum = 0.0

    for c in classifications:
        category_counts[c.category] = category_counts.get(c.category, 0) + 1
        if c.priority in priority_counts:
            priority_counts[c.priority] += 1
        if c.requires_reply:
            requires_reply_count += 1
        if c.follow_up_needed:
            follow_up_count += 1
        confidence_sum += c.confidence or 0

    avg_confidence = (confidence_sum / total_classified) if total_classified > 0 else 0

    return {
        "total_emails": total_emails,
        "total_classified": total_classified,
        "total_drafts": total_drafts,
        "category_distribution": category_counts,
        "priority_distribution": priority_counts,
        "requires_reply_count": requires_reply_count,
        "follow_up_count": follow_up_count,
        "avg_confidence": round(avg_confidence, 2),
    }


@router.post("/classify")
def classify(payload: ClassifyRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """
    Classify one email using AI. Saves result to DB if email_id provided.
    
    DESIGN DECISION: We save the classification to DB immediately.
    This means if the user refreshes, the classification is still there.
    The frontend can then show "already analyzed" emails without re-calling AI.
    Cost saving: we don't pay for the same Groq API call twice.

    HUMAN-IN-THE-LOOP: We pull the user's most recent classification
    corrections and pass them to the LLM as few-shot examples. This means
    every correction the user makes improves future classifications
    immediately - no retraining, no waiting.
    """
    recent_feedback = (
        q(db, ClassificationFeedback)
        .order_by(ClassificationFeedback.created_at.desc())
        .limit(5)
        .all()
    )
    feedback_examples = [
        {
            "subject": f.subject,
            "sender": f.sender,
            "snippet": f.snippet,
            "corrected_category": f.corrected_category,
        }
        for f in recent_feedback
    ]

    limits.llm_call(user.id)
    result = classify_email(
        subject=payload.subject,
        sender=payload.sender,
        snippet=payload.snippet,
        body=payload.body,
        feedback_examples=feedback_examples,
    )
    result.pop("_source", None)

    # Persist classification if we have an email_id
    if payload.email_id:
        try:
            existing = q(db, EmailClassification).filter(
                EmailClassification.email_id == payload.email_id
            ).first()

            if existing:
                # Update existing classification
                for key, value in result.items():
                    setattr(existing, key, value)
                existing.classified_at = datetime.utcnow()
            else:
                db.add(EmailClassification(
                    email_id=payload.email_id,
                    **result
                ))
            db.commit()
        except Exception:
            db.rollback()
            existing = q(db, EmailClassification).filter(
                EmailClassification.email_id == payload.email_id
            ).first()
            if existing:
                for key, value in result.items():
                    setattr(existing, key, value)
                existing.classified_at = datetime.utcnow()
                try:
                    db.commit()
                except Exception:
                    db.rollback()

    return result


@router.post("/bulk-classify")
def bulk_classify(
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Classify up to `limit` emails that have no stored classification."""
    classified_ids = {
        row[0] for row in q(db, EmailClassification, EmailClassification.email_id).all()
    }
    query = q(db, EmailRecord).order_by(EmailRecord.fetched_at.desc())
    if classified_ids:
        query = query.filter(EmailRecord.id.notin_(classified_ids))
    unclassified = query.limit(limit).all()

    recent_feedback = (
        q(db, ClassificationFeedback)
        .order_by(ClassificationFeedback.created_at.desc())
        .limit(5)
        .all()
    )
    feedback_examples = [
        {
            "subject": f.subject,
            "sender": f.sender,
            "snippet": f.snippet,
            "corrected_category": f.corrected_category,
        }
        for f in recent_feedback
    ]

    results: dict = {}
    for i, email in enumerate(unclassified):
        try:
            limits.llm_call(user.id)
        except HTTPException:
            break                     # stop the batch; the rest stay unclassified
        if i > 0:
            # Space out calls so a batch of emails doesn't burst past
            # Groq's free-tier requests-per-minute limit.
            time.sleep(1.2)
        result = classify_email(
            subject=email.subject,
            sender=email.sender,
            snippet=email.snippet,
            body=email.body,
            feedback_examples=feedback_examples,
        )
        result.pop("_source", None)
        existing = q(db, EmailClassification).filter(
            EmailClassification.email_id == email.id
        ).first()
        if existing:
            for key, value in result.items():
                setattr(existing, key, value)
            existing.classified_at = datetime.utcnow()
        else:
            db.add(EmailClassification(email_id=email.id, **result))
        results[email.id] = result

    db.commit()
    return {"classified": len(results), "results": results}



@router.post("/feedback")
def submit_feedback(payload: FeedbackRequest, db: Session = Depends(get_db)):
    """
    Record a user correction to an AI classification.

    This is the core of our "training without training" approach:
    1. User sees AI got it wrong (e.g. classified a recruiter email as "Spam")
    2. User picks the correct category from a dropdown
    3. We store the correction here
    4. Every future /classify call includes this correction as a few-shot
       example, so the model self-corrects for similar emails immediately

    We also update the email's stored classification so the UI reflects
    the correction right away.
    """
    feedback_id = str(uuid.uuid4())
    db.add(ClassificationFeedback(
        id=feedback_id,
        email_id=payload.email_id,
        subject=payload.subject,
        sender=payload.sender,
        snippet=payload.snippet,
        original_category=payload.original_category,
        corrected_category=payload.corrected_category,
        original_priority=payload.original_priority,
        corrected_priority=payload.corrected_priority,
    ))

    # Update the stored classification to reflect the correction
    existing = q(db, EmailClassification).filter(
        EmailClassification.email_id == payload.email_id
    ).first()
    if existing:
        existing.category = payload.corrected_category
        if payload.corrected_priority:
            existing.priority = payload.corrected_priority

    db.commit()
    return {"status": "success", "feedback_id": feedback_id}


@router.get("/feedback/stats")
def feedback_stats(db: Session = Depends(get_db)):
    """Return count of corrections submitted - shown in UI as a 'learning' indicator."""
    count = q(db, ClassificationFeedback).count()
    return {"total_corrections": count}


@router.post("/draft-reply")
def draft_reply(payload: DraftReplyRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """
    Generate and save an AI reply draft.

    First tries a GROUNDED draft (app/rag/drafts.py): related emails, and
    especially the user's own sent emails, are retrieved and the model may
    reuse their facts, returned as `sources`, with any detail it had to
    propose itself listed in `unsourced`. Falls back to the plain draft if
    retrieval finds nothing relevant or the call fails.

    SAFETY: auto-send drafts (auto=True) are never grounded. They go out
    without review, so they must not be able to carry text from the user's
    other emails to whoever wrote this one.
    """
    limits.llm_call(user.id)
    sources, unsourced = [], []
    cited = ""
    grounded = None
    if not payload.auto:
        try:
            from app.rag.drafts import generate_grounded_draft
            grounded = generate_grounded_draft(
                db, subject=payload.subject, sender=payload.sender, body=payload.body,
                email_id=payload.email_id, instructions=payload.instructions,
            )
        except Exception as e:
            print(f"[Drafts] Grounded draft unavailable: {type(e).__name__}")

    if grounded:
        reply_text = grounded["reply_draft"]
        cited = grounded["reply_draft_cited"]
        sources, unsourced = grounded["sources"], grounded["unsourced"]
    else:
        reply_text = generate_reply_draft(
            subject=payload.subject,
            sender=payload.sender,
            body=payload.body,
            instructions=payload.instructions
        )

    # Save draft to DB
    if payload.email_id:
        draft = DraftRecord(
            id=str(uuid.uuid4()),
            email_id=payload.email_id,
            draft_text=reply_text,
            instructions=payload.instructions or "",
        )
        db.add(draft)
        db.commit()

    return {"reply_draft": reply_text, "reply_draft_cited": cited or reply_text,
            "sources": sources, "unsourced": unsourced}


@router.get("/drafts/{email_id}")
def get_drafts_for_email(email_id: str, db: Session = Depends(get_db)):
    """Retrieve all saved drafts for a given email."""
    drafts = q(db, DraftRecord).filter(
        DraftRecord.email_id == email_id
    ).order_by(DraftRecord.created_at.desc()).all()

    return [
        {
            "id": d.id,
            "draft_text": d.draft_text,
            "created_at": d.created_at.isoformat(),
            "was_sent": d.was_sent
        }
        for d in drafts
    ]


@router.post("/create-draft")
def create_draft(payload: SendEmailRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Push a draft to Gmail's Drafts folder."""
    try:
        draft = create_gmail_draft(
            db, user,
            to_email=payload.to_email,
            subject=payload.subject,
            body_text=payload.body_text,
            thread_id=payload.thread_id
        )
        return {"status": "success", "draft_id": draft.get("id")}
    except GmailAuthError:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Gmail draft failed ({type(e).__name__}).")


_ADDRESS_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _known_contacts(db: Session) -> set:
    """Addresses the user has sent mail to before (from the synced Sent folder)."""
    found = set()
    for (recipient,) in q(db, SentEmailRecord, SentEmailRecord.recipient).all():
        found.update(a.lower() for a in _ADDRESS_RE.findall(recipient or ""))
    return found


def _auto_send_block_reason(db: Session, payload: SendEmailRequest) -> Optional[str]:
    """Why auto-send must not send this, or None if it may."""
    to = {a.lower() for a in _ADDRESS_RE.findall(payload.to_email)}
    if len(to) != 1:
        return "Auto-send only replies to a single recipient."
    if not to <= _known_contacts(db):
        return ("Auto-send only replies to people you've emailed before. "
                "The draft is waiting for your review.")
    if payload.thread_id:
        email = q(db, EmailRecord).filter(EmailRecord.thread_id == payload.thread_id).first()
        clf = email and q(db, EmailClassification).filter(EmailClassification.email_id == email.id).first()
        if clf and clf.category in NO_AUTO_SEND_CATEGORIES:
            return f"Auto-send never replies to {clf.category} emails."
    return None


@router.post("/send")
def send(payload: SendEmailRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """
    Send an email via the Gmail API.

    Auto-send (payload.auto) has extra guards: one recipient, someone the
    user has emailed before, and never to spam/promotions/newsletters. A
    blocked auto-send returns 409 and the draft stays for the user to review.
    """
    if payload.auto:
        reason = _auto_send_block_reason(db, payload)
        if reason:
            raise HTTPException(status_code=409, detail=reason)
    try:
        sent = send_gmail_reply(
            db, user,
            to_email=payload.to_email,
            subject=payload.subject,
            body_text=payload.body_text,
            thread_id=payload.thread_id
        )
        return {"status": "success", "message_id": sent.get("id")}
    except GmailAuthError:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Gmail send failed ({type(e).__name__}).")


# ─── Private Helpers ──────────────────────────────────────────────────────────

def _serialize_emails_with_classifications(
    emails: List[EmailRecord],
    db: Session
) -> List[dict]:
    """
    Join emails with their classifications for the API response.
    
    This is essentially doing a LEFT JOIN in Python instead of SQL.
    For production with 10k+ emails, you'd use:
        db.query(EmailRecord, EmailClassification)
          .outerjoin(EmailClassification, ...)
          .all()
    """
    email_ids = [e.id for e in emails]
    classifications = {
        c.email_id: c
        for c in q(db, EmailClassification).filter(
            EmailClassification.email_id.in_(email_ids)
        ).all()
    }

    result = []
    for email in emails:
        clf = classifications.get(email.id)
        result.append({
            "id": email.id,
            "threadId": email.thread_id,
            "subject": email.subject,
            "sender": email.sender,
            "recipient": email.recipient,
            "date": email.date_str,
            "snippet": email.snippet,
            "body": email.body,
            "fetched_at": email.fetched_at.isoformat(),
            "classification": {
                "category": clf.category,
                "priority": clf.priority,
                "confidence": clf.confidence,
                "summary": clf.summary,
                "suggestion": clf.suggestion,
                "requires_reply": clf.requires_reply,
                "follow_up_needed": clf.follow_up_needed,
            } if clf else None
        })

    return result

@router.get("/item/{email_id}")
def get_email(email_id: str, db: Session = Depends(get_db)):
    """One stored email with its classification (used to open a source cited by Ask Inbox)."""
    email = q(db, EmailRecord).filter(EmailRecord.id == email_id).first()
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    return _serialize_emails_with_classifications([email], db)[0]
