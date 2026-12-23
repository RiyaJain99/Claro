"""
ANSWERING - turn retrieved chunks into a short, cited answer.

GROUNDING RULES given to the LLM:
- Use ONLY the numbered sources; cite each fact as [1], [2].
- If the sources do not contain the answer, say so (found=false).
  Saying "not found" is a feature: an inbox assistant that guesses a
  payment date is worse than one that admits it does not know.

Citations are renumbered in the order they appear in the answer, and only
cited sources are returned, so [1] in the text always matches source 1.

If no GROQ_API_KEY is set (or the API fails), an extractive fallback
returns the best-matching sentence from the top chunk, clearly labelled.
"""

import json
import re
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.database import EmailRecord, SentEmailRecord, q
from app.llm_safety import UNTRUSTED_RULES, redact, untrusted
from app.rag.bm25 import tokenize
from app.rag.retriever import Hit, rank_emails, search

NOT_FOUND_TEXT = "I couldn't find that in your emails."
MAX_SOURCES_FOR_LLM = 6

_FACT_RE = re.compile(
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s\d{1,2}(?!\d)(?:,\s\d{4})?"
    r"|\d{1,2}:\d{2}(?:\s?(?:AM|PM|am|pm))?(?:\s?(?:IST|UTC))?"
    # Plain numbers and amounts, but not pieces of IDs like INV-2026-089 or #48291.
    r"|(?<![\w#\-/])(?:\$|Rs\.?\s?|₹)?\d[\d,]*(?:\.\d+)?(?:\s?(?:%|USD|AM|PM|am|pm|IST|UTC))?"
)
_YEAR_RE = re.compile(r"(?:19|20)\d{2}")


def _content(hit_text: str) -> str:
    """Chunk text without its context header line."""
    parts = hit_text.split("\n", 1)
    return parts[1] if len(parts) == 2 else hit_text


def _email_meta(db: Session, email_id: str) -> Dict:
    rec = q(db, EmailRecord).filter(EmailRecord.id == email_id).first()
    if rec:
        return {"subject": rec.subject, "sender": rec.sender, "date": rec.date_str, "thread_id": rec.thread_id}
    sent = q(db, SentEmailRecord).filter(SentEmailRecord.id == email_id).first()
    if sent:
        return {"subject": sent.subject, "sender": f"You, to {sent.recipient}", "date": sent.date_str,
                "thread_id": sent.thread_id}
    return {"subject": "", "sender": "", "date": "", "thread_id": ""}


def _highlights(answer: str, snippet: str) -> List[str]:
    """Facts (amounts, dates, times) from the answer that literally appear in the source."""
    marks = []
    for m in _FACT_RE.findall(answer):
        fact = m.strip().rstrip(".,")
        if _YEAR_RE.fullmatch(fact):
            continue
        if len(fact) >= 2 and fact.lower() in snippet.lower() and fact not in marks:
            marks.append(fact)
    return marks


def describe_source(db: Session, hit: Hit, n: int, answer: str = "") -> Dict:
    meta = _email_meta(db, hit.email_id)
    snippet = _content(hit.text)
    if len(snippet) > 600:
        snippet = snippet[:600].rsplit(" ", 1)[0] + "…"
    return {
        "n": n,
        "email_id": hit.email_id,
        "thread_id": meta["thread_id"],
        "subject": meta["subject"],
        "sender": meta["sender"],
        "date": meta["date"],
        "source_type": hit.source_type,
        "attachment": hit.attachment_name or None,
        "page": hit.page or None,
        "snippet": snippet,
        "highlights": _highlights(answer, snippet) if answer else [],
    }


def _label(db: Session, hit: Hit) -> str:
    meta = _email_meta(db, hit.email_id)
    where = f"attachment {hit.attachment_name}, page {hit.page}" if hit.source_type == "attachment" else "email body"
    return f"{meta['sender']} | {meta['subject']} | {meta['date']} | {where}"


def _renumber(answer: str, n_sources: int):
    """Renumber [n] markers in order of first use. Returns (text, old_numbers_in_new_order)."""
    order: List[int] = []
    for m in re.finditer(r"\[(\d+)\]", answer):
        k = int(m.group(1))
        if 1 <= k <= n_sources and k not in order:
            order.append(k)
    mapping = {old: new for new, old in enumerate(order, start=1)}

    def sub(m):
        k = int(m.group(1))
        return f"[{mapping[k]}]" if k in mapping else ""

    text = re.sub(r"\s?\[(\d+)\]", lambda m: (" " + sub(m)) if sub(m) else "", answer)
    return re.sub(r"\s+([.,;:])", r"\1", text).strip(), order


def _llm_answer(db: Session, question: str, hits: List[Hit]) -> Optional[Dict]:
    """Ask the LLM; returns None if no API key or the call fails."""
    from app.ai import MODEL, _create_completion_with_retry, get_groq_client

    try:
        client = get_groq_client()
    except EnvironmentError:
        return None

    sources_text = "\n\n".join(
        f"[{i}] ({redact(_label(db, h))})\n{untrusted(_content(h.text), limit=1800)}"
        for i, h in enumerate(hits, start=1)
    )
    system_prompt = (
        "You answer questions about the user's own mailbox. Use ONLY the numbered sources below.\n"
        "Rules:\n"
        "- Cite every fact with its source number in square brackets, e.g. [1] or [2].\n"
        "- Copy amounts, dates, times and names exactly as written in the sources.\n"
        "- Answer in 1 to 3 short sentences. Address the user as 'you'.\n"
        "- Emails marked 'You, to ...' were sent BY the user.\n"
        "- If the sources do not contain the answer, set found to false. Never guess.\n"
        'Return JSON only: {"found": true or false, "answer": "..."}\n'
        + UNTRUSTED_RULES
    )
    user_prompt = f"Sources:\n{sources_text}\n\nQuestion: {question}"
    try:
        response = _create_completion_with_retry(
            client,
            model=MODEL,
            messages=[{"role": "system", "content": system_prompt},
                      {"role": "user", "content": user_prompt}],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=900,
            reasoning_effort="low",
        )
        data = json.loads(response.choices[0].message.content or "{}")
        return {"found": bool(data.get("found")), "answer": str(data.get("answer", "")).strip()}
    except Exception as e:
        print(f"[RAG] LLM answer failed: {type(e).__name__}")
        return None


def _extractive_answer(question: str, hits: List[Hit]) -> Dict:
    """No-LLM fallback: the sentence from the top chunk that shares the most words with the question."""
    q_terms = set(tokenize(question))
    best_sentence, best_overlap = "", 0
    for hit in hits[:3]:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", _content(hit.text)):
            overlap = len(q_terms & set(tokenize(sentence)))
            if overlap > best_overlap:
                best_sentence, best_overlap = sentence.strip(), overlap
                best_hit = hit
    if best_overlap == 0:
        return {"found": False, "answer": NOT_FOUND_TEXT, "cited": []}
    return {"found": True, "answer": f"{best_sentence} [1]", "cited": [best_hit]}


def answer_question(db: Session, question: str, email_id: Optional[str] = None) -> Dict:
    """Full RAG answer for the Ask Inbox page (or one email when email_id is given)."""
    hits = search(db, question, top_k=MAX_SOURCES_FOR_LLM, email_id=email_id)
    retrieved = rank_emails(hits)
    if not hits:
        return {"found": False, "answer": NOT_FOUND_TEXT, "sources": [], "mode": "none",
                "retrieved_email_ids": []}

    llm = _llm_answer(db, question, hits)
    if llm is None:
        ext = _extractive_answer(question, hits)
        sources = [describe_source(db, h, i, ext["answer"]) for i, h in enumerate(ext["cited"], start=1)]
        return {"found": ext["found"], "answer": ext["answer"], "sources": sources,
                "mode": "extractive", "retrieved_email_ids": retrieved}

    if not llm["found"] or not llm["answer"]:
        return {"found": False, "answer": NOT_FOUND_TEXT, "sources": [], "mode": "llm",
                "retrieved_email_ids": retrieved}

    text, order = _renumber(llm["answer"], len(hits))
    cited_hits = [hits[k - 1] for k in order]
    sources = [describe_source(db, h, i, text) for i, h in enumerate(cited_hits, start=1)]
    return {"found": True, "answer": text, "sources": sources, "mode": "llm",
            "retrieved_email_ids": retrieved}
