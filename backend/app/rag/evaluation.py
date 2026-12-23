"""
EVALUATION - measure retrieval and answers on a fixed question set.

Each test question says which email should be found and which words the
answer must contain (or that the honest answer is "not found"):

  {"question": "Which invoices are still unpaid?",
   "expected_subject_contains": "INV-2026-089",
   "answer_should_contain": ["1,250"]}

  {"question": "What is my dentist appointment time?",
   "should_be_not_found": true}

Metrics:
- hit_rate_at_5: share of answerable questions whose expected email is among
  the top 5 retrieved emails (the core retrieval metric).
- mrr: mean reciprocal rank of that email (1.0 = always ranked first).
- answer_accuracy: share of answerable questions whose answer contains all
  required strings.
- not_found_correct: unanswerable questions where the app said "not found"
  instead of guessing.

Question sets: eval/demo_questions.json for the demo mailbox. For a real
inbox, write eval/questions.json with questions about your own emails.
Run from backend/:  python run_eval.py --sync
"""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from sqlalchemy.orm import Session

from app.database import EmailRecord, RagEvalRun, SentEmailRecord, q
from app.rag.answer import answer_question
from app.rag.embeddings import get_embedder, get_reranker
from app.rag.retriever import rank_emails, search

EVAL_DIR = Path(__file__).resolve().parent.parent.parent / "eval"


def question_file(demo: bool) -> Path:
    custom = EVAL_DIR / "questions.json"
    if not demo and custom.exists():
        return custom
    return EVAL_DIR / "demo_questions.json"


def _subject_of(db: Session, email_id: str) -> str:
    rec = q(db, EmailRecord).filter(EmailRecord.id == email_id).first()
    if rec:
        return rec.subject or ""
    sent = q(db, SentEmailRecord).filter(SentEmailRecord.id == email_id).first()
    return sent.subject if sent else ""


def run_evaluation(db: Session, questions: List[Dict], with_answers: bool = True,
                   pause_seconds: float = 0.0) -> Dict:
    rows = []
    hits_at_5 = rr_sum = answerable = answer_ok = 0
    nf_total = nf_ok = 0
    llm_used = False

    for q in questions:
        hits = search(db, q["question"], top_k=12)
        ranked = rank_emails(hits)[:5]
        subjects = [_subject_of(db, eid) for eid in ranked]

        # retrieved_ids lets the quality page open what was found instead of a miss.
        row = {"question": q["question"], "retrieved": subjects, "retrieved_ids": ranked}
        if q.get("should_be_not_found"):
            nf_total += 1
            row["kind"] = "not_found"
            if with_answers:
                ans = answer_question(db, q["question"])
                llm_used = llm_used or ans["mode"] == "llm"
                row["answer"] = ans["answer"]
                row["passed"] = not ans["found"]
                nf_ok += int(row["passed"])
        else:
            answerable += 1
            row["kind"] = "answerable"
            target = q["expected_subject_contains"].lower()
            rank = next((i + 1 for i, s in enumerate(subjects) if target in (s or "").lower()), None)
            row["expected"] = q["expected_subject_contains"]
            row["rank"] = rank
            if rank:
                hits_at_5 += 1
                rr_sum += 1.0 / rank
            if with_answers:
                ans = answer_question(db, q["question"])
                llm_used = llm_used or ans["mode"] == "llm"
                needed = [s.lower() for s in q.get("answer_should_contain", [])]
                ok = ans["found"] and all(s in ans["answer"].lower() for s in needed)
                row["answer"] = ans["answer"]
                row["answer_correct"] = ok
                answer_ok += int(ok)
        rows.append(row)
        if pause_seconds:
            time.sleep(pause_seconds)   # stay under the LLM's free-tier rate limit

    reranker = get_reranker()
    return {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "questions": len(questions),
        "answerable": answerable,
        "hit_rate_at_5": round(hits_at_5 / answerable, 4) if answerable else None,
        "mrr": round(rr_sum / answerable, 4) if answerable else None,
        "answer_accuracy": round(answer_ok / answerable, 4) if (answerable and with_answers) else None,
        "not_found_total": nf_total,
        "not_found_correct": nf_ok if with_answers else None,
        "embedder": get_embedder().name,
        "reranker": reranker.name if reranker else None,
        "answers_by": "llm" if llm_used else ("extractive" if with_answers else "not run"),
        "rows": rows,
    }


def save_run(db: Session, results: Dict) -> str:
    run_id = str(uuid.uuid4())
    db.add(RagEvalRun(id=run_id, results_json=json.dumps(results)))
    db.commit()
    return run_id


def latest_run(db: Session):
    run = q(db, RagEvalRun).order_by(RagEvalRun.created_at.desc()).first()
    return json.loads(run.results_json) if run else None


def main() -> None:
    import argparse

    from app.database import SessionLocal, User, create_tables
    from app.rag.index import sync_mailbox

    parser = argparse.ArgumentParser(description="Run the RAG test set and print the metrics.")
    parser.add_argument("--no-answers", action="store_true", help="retrieval metrics only (no LLM calls)")
    parser.add_argument("--sync", action="store_true", help="sync the mailbox before evaluating")
    parser.add_argument("--user-email", help="evaluate this signed-in Gmail user's mailbox "
                                             "(with eval/questions.json); default: the demo mailbox")
    args = parser.parse_args()

    create_tables()
    db = SessionLocal()
    if args.user_email:
        user = db.query(User).filter(User.email == args.user_email.lower()).first()
        if user is None:
            raise SystemExit(f"No user {args.user_email}; sign in to Claro with that account first.")
    else:
        user = db.query(User).filter(User.email == "eval@demo.local").first()
        if user is None:
            user = User(email="eval@demo.local", is_demo=True)
            db.add(user)
            db.commit()
    db.info["user_id"] = user.id
    demo = user.is_demo
    if args.sync or (demo and not q(db, EmailRecord).first()):
        print(sync_mailbox(db, user))
    path = question_file(demo)
    qs = json.loads(path.read_text())
    print(f"Question set: {path.name} ({len(qs)} questions)")
    res = run_evaluation(db, qs, with_answers=not args.no_answers, pause_seconds=0 if args.no_answers else 2.0)
    res["question_set"] = path.name
    save_run(db, res)
    for r in res["rows"]:
        if r["kind"] == "answerable":
            status = f"rank {r['rank']}" if r["rank"] else "MISSED"
            if "answer_correct" in r:
                status += ", answer ok" if r["answer_correct"] else ", answer wrong"
        else:
            status = "not run" if "passed" not in r else ("said not found" if r["passed"] else "GUESSED")
        print(f"- {r['question']}  ->  {status}")
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=2))
