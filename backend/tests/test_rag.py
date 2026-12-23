import json

from app.rag.answer import _renumber
from app.rag.bm25 import BM25, tokenize
from app.rag.chunking import chunk_attachment, chunk_email, split_paragraphs


def test_tokenize_keeps_amounts_and_digits():
    toks = tokenize("Invoice #INV-2026-089 for $1,250.00 is overdue")
    assert "1,250.00" in toks and "1250" in toks and "inv" in toks and "089" in toks


def test_bm25_ranks_exact_match_first():
    bm = BM25(["the cat sat", "invoice 089 overdue", "weekly newsletter"])
    scores = bm.scores("overdue invoice")
    assert scores.index(max(scores)) == 1


def test_split_paragraphs_respects_limit_and_keeps_text():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(8))
    pieces = split_paragraphs(text, max_chars=400)
    assert len(pieces) > 1
    assert all(len(p) <= 800 for p in pieces)
    assert "Paragraph 7" in pieces[-1]


def test_email_chunks_have_context_header():
    chunks = chunk_email("m1", "Invoice overdue", "billing@x.io", "me", "Aug 7", "<p>Due Aug 1</p>")
    assert chunks[0].text.startswith("Email from billing@x.io. Subject: Invoice overdue.")
    assert "Due Aug 1" in chunks[0].content and "<p>" not in chunks[0].content


def test_attachment_chunks_keep_page_numbers():
    chunks = chunk_attachment("m1", "Roadmap", "sarah", "R.pdf", ["page one text", "", "page three text"])
    assert [c.page for c in chunks] == [1, 3]
    assert chunks[1].chunk_id.startswith("m1:att:R.pdf:3")


def test_pdf_text_extraction(tmp_path):
    from reportlab.pdfgen import canvas
    from app.rag.pdf_text import extract_pdf_pages
    pdf = tmp_path / "t.pdf"
    c = canvas.Canvas(str(pdf))
    c.drawString(72, 720, "Budget cap is 400 dollars")
    c.showPage()
    c.drawString(72, 720, "Beta launch Sept 15")
    c.save()
    pages = extract_pdf_pages(pdf.read_bytes())
    assert len(pages) == 2 and "400" in pages[0] and "Sept 15" in pages[1]


def test_renumber_citations():
    text, order = _renumber("Paid on Aug 3 [3]. Bill was $842 [1] and again [3].", 4)
    assert order == [3, 1]
    assert "[1]" in text and "[2]" in text and "[3]" not in text


def test_sync_indexes_demo_mailbox(synced, client):
    assert synced["mode"] == "demo"
    assert synced["inbox_emails"] >= 19 and synced["sent_emails"] >= 5 and synced["attachments"] == 2
    status = client.get("/rag/status").json()
    assert status["chunks"] >= 30 and status["embedder"] == "hashing-fallback"


def test_search_finds_overdue_invoice(synced, user_db):
    from app.rag.retriever import rank_emails, search
    db = user_db
    hits = search(db, "Which invoice is overdue and how much is it?", top_k=8)
    assert "msg_004" in rank_emails(hits)[:3]


def test_search_reaches_attachment_pages(synced, user_db):
    from app.rag.retriever import search
    db = user_db
    hits = search(db, "Groq LLM integration budget cap per month", top_k=5)
    assert any(h.source_type == "attachment" and h.page == 2 for h in hits)


def test_ask_extractive_answer_cites_source(client, synced):
    r = client.post("/rag/ask", json={"question": "How much was the AWS bill for July?"})
    data = r.json()
    assert r.status_code == 200 and data["mode"] == "extractive" and data["found"]
    assert "842.17" in data["answer"] and data["sources"][0]["email_id"] == "msg_008"
    assert any("842.17" in h for h in data["sources"][0]["highlights"])


def test_ask_scoped_to_one_email(client, synced):
    r = client.post("/rag/ask", json={"question": "What is the budget cap?", "email_id": "msg_001"})
    data = r.json()
    assert all(s["email_id"] == "msg_001" for s in data["sources"])


def test_attachments_endpoint(client, synced):
    data = client.get("/rag/attachments/msg_001").json()
    assert data == [{"filename": "Q3_Roadmap.pdf", "pages": 3, "size_bytes": 186412, "searchable": True}]


def test_eval_retrieval_only(client, synced):
    r = client.post("/rag/eval/run?with_answers=false")
    res = r.json()
    assert r.status_code == 200 and res["answerable"] == 20 and res["not_found_total"] == 3
    assert 0 <= res["hit_rate_at_5"] <= 1
    assert client.get("/rag/eval/latest").json()["hit_rate_at_5"] == res["hit_rate_at_5"]
    row = res["rows"][0]
    assert len(row["retrieved_ids"]) == len(row["retrieved"]) > 0


class _FakeResp:
    def __init__(self, content):
        self.choices = [type("C", (), {"message": type("M", (), {"content": content})()})()]


class _FakeClient:
    def __init__(self, content):
        self.chat = type("Chat", (), {"completions": type("Comp", (), {
            "create": staticmethod(lambda **kw: _FakeResp(content))})()})()


def test_grounded_draft_strips_markers_and_flags_unsourced(client, synced, monkeypatch):
    import app.ai as ai
    content = json.dumps({
        "draft": "Hi David,\n\nSSO works with Okta on the Enterprise plan [1], and EU hosting is in eu-west-1 [1]. "
                 "Would Thursday at 3 pm work for a demo?\n\nBest,\nSam",
        "unsourced_facts": ["Thursday at 3 pm", "a phrase that is not in the draft"],
    })
    monkeypatch.setattr(ai, "get_groq_client", lambda: _FakeClient(content))
    r = client.post("/emails/draft-reply", json={
        "email_id": "msg_006", "subject": "Customer Inquiry: Enterprise Plan Pricing & Security Compliance",
        "sender": "david.k@enterpriseclient.org",
        "body": "Could you provide pricing, a SOC2 report, and SAML / Okta SSO support?",
    })
    data = r.json()
    assert r.status_code == 200
    assert "[1]" not in data["reply_draft"] and "Okta" in data["reply_draft"]
    # The cited copy keeps the markers, and is otherwise the same text.
    assert "Enterprise plan [1]," in data["reply_draft_cited"]
    assert data["reply_draft_cited"].replace(" [1]", "") == data["reply_draft"]
    assert data["unsourced"] == ["Thursday at 3 pm"]
    assert len(data["sources"]) == 1 and data["sources"][0]["email_id"] != "msg_006"


def test_llm_answer_path_renumbers_and_returns_cited_sources(client, synced, monkeypatch, user_db):
    import app.ai as ai
    from app.rag.retriever import search
    db = user_db
    hits = search(db, "Which invoices are still unpaid, and when were they due?", top_k=6)
    k = next(i for i, h in enumerate(hits, start=1) if h.email_id == "msg_004")
    content = json.dumps({"found": True, "answer": f"Invoice #INV-2026-089 for $1,250.00 is unpaid; it was due Aug 1, 2026 [{k}]."})
    monkeypatch.setattr(ai, "get_groq_client", lambda: _FakeClient(content))
    data = client.post("/rag/ask", json={"question": "Which invoices are still unpaid, and when were they due?"}).json()
    assert data["mode"] == "llm" and data["answer"].endswith("[1].")
    assert len(data["sources"]) == 1 and data["sources"][0]["email_id"] == "msg_004"
    assert "$1,250.00" in data["sources"][0]["highlights"]


def test_llm_not_found(client, synced, monkeypatch):
    import app.ai as ai
    monkeypatch.setattr(ai, "get_groq_client", lambda: _FakeClient(json.dumps({"found": False, "answer": ""})))
    data = client.post("/rag/ask", json={"question": "When is my dentist appointment?"}).json()
    assert data["found"] is False and data["sources"] == []


def test_search_cache_outlives_session(client, synced):
    """The retriever cache must still work after the session that filled it
    has committed and closed (a later request uses a new session)."""
    from app.database import SessionLocal
    from app.rag.retriever import search

    first = SessionLocal()
    first.info["user_id"] = client.user_id
    assert search(first, "AWS bill")
    first.commit()   # expires every ORM object loaded by this session
    first.close()

    second = SessionLocal()
    second.info["user_id"] = client.user_id
    try:
        hits = search(second, "Kestrel AI interview")
        assert hits and hits[0].text
    finally:
        second.close()


def test_light_stemming_matches_word_forms():
    from app.rag.bm25 import tokenize
    assert tokenize("monthly cap") == tokenize("month capped")
    assert tokenize("invoices replies meeting") == tokenize("invoice reply meet")
    assert tokenize("scheduled") == tokenize("schedule")
    assert tokenize("status analysis") == ["status", "analysis"]


def test_demo_inbox_load_indexes_sent_mail_and_pdfs(client):
    """Opening the inbox in demo mode is enough for Ask Inbox and attachments."""
    assert client.get("/emails?max_results=20").status_code == 200
    status = client.get("/rag/status").json()
    assert status["sent_indexed"] >= 5 and status["attachments"] == 2
    files = client.get("/rag/attachments/msg_001").json()
    assert files and files[0]["filename"] == "Q3_Roadmap.pdf"


def test_single_user_database_is_moved_aside(tmp_path, monkeypatch):
    """A database from the single-user version is renamed, never deleted, and replaced."""
    import sqlalchemy as sa
    import app.database as database
    path = tmp_path / "email_agent.db"
    old = sa.create_engine(f"sqlite:///{path}")
    with old.begin() as conn:
        conn.execute(sa.text("CREATE TABLE emails (id VARCHAR PRIMARY KEY, subject TEXT)"))
        conn.execute(sa.text("INSERT INTO emails VALUES ('m1', 'old mail')"))
    old.dispose()
    monkeypatch.setattr(database, "engine", sa.create_engine(f"sqlite:///{path}"))
    monkeypatch.setattr(database, "IS_SQLITE", True)      # also when the suite runs on Postgres
    database.create_tables()
    backup = tmp_path / "email_agent.single-user-backup.db"
    assert backup.exists()
    cols = {c["name"] for c in sa.inspect(database.engine).get_columns("emails")}
    assert "user_id" in cols
