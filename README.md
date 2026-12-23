<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:6366F1,100:22D3EE&height=220&section=header&text=Claro&fontSize=80&fontColor=ffffff&fontAlignY=38&desc=AI%20Email%20Intelligence%20Platform&descAlignY=58&descSize=20&animation=fadeIn" width="100%"/>

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&duration=2600&pause=900&color=6366F1&center=true&vCenter=true&width=640&lines=Your+inbox%2C+finally+clear.;Gmail+%2B+Groq+GPT-OSS+%2B+FastAPI;Classify.+Summarize.+Draft.+Send.;Human-in-the-loop%2C+not+black-box." />

<br/>

[![React](https://img.shields.io/badge/React_19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)](.)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](.)
[![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)](.)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](.)
[![Groq](https://img.shields.io/badge/Groq-GPT--OSS_20B-F55036?style=for-the-badge&logo=data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI+PHBhdGggZmlsbD0iI2ZmZiIgZD0iTTEyIDJMMiAyMmgyMHoiLz48L3N2Zz4=&logoColor=white)](.)
[![Gmail API](https://img.shields.io/badge/Gmail_API-EA4335?style=for-the-badge&logo=gmail&logoColor=white)](.)

</div>

<br/>

## What is this

**Claro** connects to Gmail and uses an LLM to triage your inbox for you — every email gets classified into one of 18 intent-aware categories, tagged with a priority, summarized in a sentence, and (if it needs one) given a one-click AI-drafted reply. With **Ask Inbox**, you can ask questions in plain English and get answers built only from your own emails and PDF attachments, with a numbered source for every claim. Each person signs in with their own Google account and sees only their own mail.

<div align="center">
<table>
<tr>
<td width="33%" align="center">🧠<br/><b>AI Classification</b><br/><sub>18 categories · priority · confidence</sub></td>
<td width="33%" align="center">⚡<br/><b>Smart Replies</b><br/><sub>one-click AI drafts, sent via Gmail</sub></td>
<td width="33%" align="center">🛡️<br/><b>Private by default</b><br/><sub>local SQLite · read-only scopes</sub></td>
</tr>
<tr>
<td width="33%" align="center">🔎<br/><b>Ask Inbox (RAG)</b><br/><sub>cited answers from emails and PDFs</sub></td>
<td width="33%" align="center">✍️<br/><b>Grounded drafts</b><br/><sub>replies reuse what you already wrote</sub></td>
<td width="33%" align="center">📏<br/><b>Measured quality</b><br/><sub>Found-in-top-5 and answer accuracy</sub></td>
</tr>
</table>
</div>

## How it decides

Claro doesn't send every email to the LLM. A regex pre-filter catches the obvious stuff (newsletters, promos, shipping notices) in ~5ms; everything ambiguous goes to Groq's `openai/gpt-oss-20b` with a structured JSON schema (category, priority, confidence, summary, suggestion, `requires_reply`, `follow_up_needed`). When you correct a bad label, that correction is stored and replayed to the model as a few-shot example on every future call — the classifier improves per-user with zero fine-tuning.

```mermaid
flowchart LR
    A[Gmail API] -->|fetch| B[FastAPI backend]
    B -->|cache| C[(SQLite)]
    B -->|ambiguous email| D[Groq · GPT-OSS 20B]
    D -->|category · priority · summary| B
    B -->|REST + CORS| E[React / Vite frontend]
    E -->|correction| B
    B -->|few-shot examples| D
```

## Ask Inbox: how the RAG pipeline works

```mermaid
flowchart LR
    A[Inbox, sent mail, PDF attachments] --> B[Chunk ~700 chars<br/>with sender/subject/date header]
    B --> C[bge-small embeddings<br/>on CPU, stored in SQLite]
    Q[Question] --> D[Hybrid search<br/>BM25 + vectors, fused with RRF]
    C --> D
    D --> E[Cross-encoder rerank]
    E --> F[Groq LLM answers<br/>only from the top chunks, cites n]
    F --> G[Answer + numbered sources]
```

- **Hybrid retrieval.** Vector search finds meaning ("unpaid" ≈ "overdue"); BM25 finds exact tokens (invoice numbers, amounts, names). The two rankings are merged with Reciprocal Rank Fusion, then a cross-encoder reranks the top 20.
- **Grounded answers.** The model sees only the retrieved chunks, must cite them as `[n]`, and says *"I couldn't find that in your emails"* instead of guessing.
- **Attachments.** PDF attachments are split by page, so a source can be *Q3_Roadmap.pdf, page 2*. Each email has a box for questions about it and its files.
- **Grounded reply drafts.** Drafts reuse facts from your sent mail and related emails, and open on a Reply Draft page with each fact's source beside it. Details with no source (a new date or price) are highlighted so you check them before sending.
- **Evaluation.** `python run_eval.py --sync` runs a fixed question set and reports *Found in top 5* (hit rate@5), MRR, answer accuracy and correct "not found" answers. The **Retrieval Quality** page shows the same numbers, and each miss lists what search found instead. Demo mode uses `backend/eval/demo_questions.json`; for your own inbox, add `backend/eval/questions.json` with questions whose answers you know.

No vector database: at inbox scale (thousands of chunks) a NumPy matrix multiply over embeddings stored in SQLite is fast enough, and one less service to run.

## Stack

<div align="center">
<img src="https://go-skill-icons.vercel.app/api/icons?i=react,typescript,vite,tailwind,fastapi,python,sqlite,gmail" />
</div>

| Layer | Tech |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, Framer Motion, Recharts |
| Backend | FastAPI, SQLAlchemy, Pydantic |
| AI | Groq (`openai/gpt-oss-20b`), rule-based pre-filter |
| Retrieval | fastembed (`BAAI/bge-small-en-v1.5`, ms-marco MiniLM reranker), BM25, NumPy, pypdf |
| Data | Gmail API (OAuth2, PKCE), SQLite locally / Postgres when hosted |

## Getting started

```bash
# backend
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example app/.env        # add your GROQ_API_KEY
uvicorn app.main:app --reload --port 8001

# frontend
cd frontend
npm install
npm run dev -- --port 5174
```

Open `http://localhost:5174` and click **Try the demo** for the sample mailbox. **Sign in with Google** appears once Google sign-in is set up (a `backend/credentials.json`, or `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `app/.env`; see [DEPLOY.md](DEPLOY.md)).

With Gmail connected, open **Ask Inbox** and click **Sync for search** to index your recent inbox, sent mail and PDF attachments (the demo mailbox is indexed automatically). To run the tests and the retrieval evaluation:

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q tests
python run_eval.py --sync           # add --no-answers to test search only
```

## Accounts and privacy

- **Separate accounts.** Every table is keyed by user, every query is filtered by the signed-in user, and the database refuses any query on mail data that has no user attached. Two people never see each other's mail, drafts, labels or search index.
- **Sessions and tokens.** Sign-in is Google OAuth with PKCE. The session is a signed, HttpOnly cookie. Google tokens are stored encrypted (Fernet, key from `SECRET_KEY`).
- **What reaches the AI.** Email text is sent to Groq to classify, answer and draft. Before that, one-time codes, passwords, API keys, card numbers (Luhn-checked), Aadhaar, PAN and account numbers are replaced with `[redacted]`. Email text is wrapped as untrusted data, and the model is told never to follow instructions inside it.
- **Prompt injection and auto-send.** A draft that may be sent without review is written from that one email only, never from your other mail. Auto-send goes only to a single person you have emailed before, and never to spam, promotions, newsletters or social mail.
- **Display.** Email bodies are shown as plain text (HTML is converted to text on the server), so a sender's markup or script never runs in Claro.
- **Delete anytime.** *Delete my data* revokes Claro's Google access and deletes everything stored for the account. Demo accounts are deleted on log out, or after 24 hours.

To deploy the whole app as one Docker container (Hugging Face Spaces or any Docker host), see [DEPLOY.md](DEPLOY.md).

## API surface

```
GET   /health                     GET /health/ai
GET   /auth/login   /auth/callback   /auth/demo   /auth/status
POST  /auth/logout                POST /auth/delete-account
GET   /emails                     GET /emails/analytics        GET /emails/item/{id}
POST  /emails/classify            POST /emails/bulk-classify
POST  /emails/draft-reply         GET  /emails/drafts/{id}
POST  /emails/create-draft        POST /emails/send
POST  /emails/feedback            GET  /emails/feedback/stats
GET   /rag/status                 POST /rag/sync        POST /rag/reindex
POST  /rag/ask                    GET  /rag/attachments/{email_id}
POST  /rag/eval/run               GET  /rag/eval/latest
```

<div align="center">
<br/>

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:22D3EE,100:6366F1&height=120&section=footer" width="100%"/>

</div>
