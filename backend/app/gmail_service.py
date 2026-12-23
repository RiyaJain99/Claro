"""
GMAIL SERVICE - every Gmail API call, made with the signed-in user's own
Google token. Demo visitors get the built-in fictional mailbox instead.

Real users never fall back to demo data: if Google rejects their token
(expired, revoked, or the 7-day limit while the app is in Google's testing
mode), GmailAuthError is raised and the API answers 401 so they sign in again.
"""

import base64
import re
import html as html_lib
from email.utils import parseaddr
from html.parser import HTMLParser
import json
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from sqlalchemy.orm import Session

from app.config import SCOPES
from app.database import User
from app.security import decrypt_token, encrypt_token


class GmailAuthError(Exception):
    """The user's Google sign-in is no longer valid; they need to sign in again."""


MOCK_EMAILS = [
    {
        "id": "msg_001",
        "threadId": "thread_001",
        "subject": "Q3 Product Roadmap Review & Resource Allocation",
        "sender": "sarah.chen@techcorp.com",
        "recipient": "me@domain.com",
        "date": "Fri, 07 Aug 2026 09:15:00 +0000",
        "snippet": "Hi team, please find attached the revised Q3 product roadmap. We need to finalize resource allocation for the AI Email Agent module before Monday's planning meeting.",
        "body": "Hi team,\n\nPlease find attached the revised Q3 product roadmap. We need to finalize resource allocation for the AI Email Agent module before Monday's planning meeting.\n\nKey discussion points:\n1. Backend API scaling & database connection pooling\n2. Frontend UI polish and user feedback integration\n3. Integration of Groq LLM model for zero-shot classification\n\nPlease reply with your availability for a 30-minute sync tomorrow afternoon.\n\nBest regards,\nSarah Chen\nVP of Product",
    },
    {
        "id": "msg_002",
        "threadId": "thread_002",
        "subject": "URGENT: Production Database Connection Timeout Spike",
        "sender": "alerts@pagerduty.com",
        "recipient": "me@domain.com",
        "date": "Fri, 07 Aug 2026 08:42:00 +0000",
        "snippet": "[ALERT HIGH SEVERITY] Database connection pool exhausted on us-east-1 prod instance db-primary-02. Immediate action required.",
        "body": "[ALERT HIGH SEVERITY]\nIncident #48291: Database connection pool exhausted on us-east-1 prod instance db-primary-02.\n\nTime triggered: 08:41:20 UTC\nAffected service: User Auth & Analytics Service\nCurrent latency: > 4500ms (threshold: 500ms)\n\nPlease check active query log and scale replica pool.",
    },
    {
        "id": "msg_003",
        "threadId": "thread_003",
        "subject": "Candidate Application: Senior Full-Stack Engineer - Alex Rivera",
        "sender": "alex.rivera.dev@gmail.com",
        "recipient": "hiring@domain.com",
        "date": "Thu, 06 Aug 2026 18:20:00 +0000",
        "snippet": "Dear Hiring Manager, I am submitting my application for the Senior Full-Stack Engineer role. With 6+ years building React and Python microservices...",
        "body": "Dear Hiring Manager,\n\nI am submitting my application for the Senior Full-Stack Engineer role at your company. With 6+ years of experience building high-performance React and FastAPI web applications, I am confident I can add immediate value to your engineering team.\n\nI have attached my resume and portfolio links.\n\nLooking forward to hearing from you,\nAlex Rivera",
    },
    {
        "id": "msg_004",
        "threadId": "thread_004",
        "subject": "Invoice #INV-2026-089 Overdue Notice",
        "sender": "billing@cloudservices.io",
        "recipient": "me@domain.com",
        "date": "Thu, 06 Aug 2026 14:10:00 +0000",
        "snippet": "Friendly reminder: Payment for Invoice #INV-2026-089 ($1,250.00 USD) was due on Aug 1, 2026. Please update your payment method.",
        "body": "Hi there,\n\nThis is a notification that invoice #INV-2026-089 for $1,250.00 USD (Cloud Hosting & Inference API Usage) remains unpaid.\n\nDue Date: Aug 1, 2026\nStatus: OVERDUE (6 days)\n\nTo avoid service interruption, please log in to your billing portal and process payment at your earliest convenience.\n\nThank you,\nCloudServices Billing Team",
    },
    {
        "id": "msg_005",
        "threadId": "thread_005",
        "subject": "Weekly Tech Newsletter: What's New in FastAPI 0.128 & React 19",
        "sender": "editor@devweekly.io",
        "recipient": "me@domain.com",
        "date": "Wed, 05 Aug 2026 11:00:00 +0000",
        "snippet": "In this edition: React 19 Server Components deep dive, FastAPI performance tricks, and top open-source AI tools of the month.",
        "body": "Welcome to DevWeekly Issue #312!\n\nThis week we cover:\n- React 19 Action hooks and transition state management\n- FastAPI asynchronous connection pool best practices\n- LLM structured outputs with Pydantic v2\n\nClick here to read the full issue online.",
    },
    {
        "id": "msg_006",
        "threadId": "thread_006",
        "subject": "Customer Inquiry: Enterprise Plan Pricing & Security Compliance",
        "sender": "david.k@enterpriseclient.org",
        "recipient": "sales@domain.com",
        "date": "Wed, 05 Aug 2026 09:30:00 +0000",
        "snippet": "Hello Sales Team, Our organization is evaluating your platform for 250+ users. Do you support SOC2 Type II compliance and custom SSO integration?",
        "body": "Hello Sales Team,\n\nOur procurement and security team is currently evaluating your email AI solution for deployment across our enterprise (approx 250 users).\n\nCould you please provide:\n1. Enterprise tier pricing schedule\n2. SOC2 Type II compliance report\n3. Support for SAML / Okta SSO integration\n\nWe would love to schedule a quick demo call this week.\n\nThanks,\nDavid Kaplan\nIT Security Director",
    }
]


# ─── Credentials ──────────────────────────────────────────────────────────────

def credentials_for(db: Session, user: User) -> Credentials:
    """The user's Google credentials, refreshed (and re-saved encrypted) when expired."""
    if user.is_demo or not user.token_encrypted:
        raise GmailAuthError("No Google account connected.")
    try:
        info = json.loads(decrypt_token(user.token_encrypted))
        creds = Credentials.from_authorized_user_info(info, SCOPES)
    except (ValueError, KeyError) as e:
        raise GmailAuthError(str(e)) from e
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as e:
            raise GmailAuthError("Google sign-in expired.") from e
        except TransportError as e:
            raise HTTPException(status_code=503, detail="Couldn't reach Google. Try again shortly.") from e
        user.token_encrypted = encrypt_token(creds.to_json())
        db.commit()
    if not creds.valid:
        raise GmailAuthError("Google sign-in expired.")
    return creds


def gmail_service_for(db: Session, user: User):
    return build("gmail", "v1", credentials=credentials_for(db, user), cache_discovery=False)


def _call(request):
    """Execute a Gmail API request, turning auth failures into GmailAuthError."""
    try:
        return request.execute()
    except RefreshError as e:
        raise GmailAuthError("Google sign-in expired.") from e
    except TransportError as e:
        raise HTTPException(status_code=503, detail="Couldn't reach Google. Try again shortly.") from e
    except HttpError as e:
        if e.resp is not None and e.resp.status in (401, 403) and "insufficient" not in str(e).lower():
            raise GmailAuthError("Google rejected the request; sign in again.") from e
        raise


def profile_email(creds: Credentials) -> str:
    """The Gmail address of freshly granted credentials (used to create the account)."""
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    return service.users().getProfile(userId="me").execute()["emailAddress"].lower()


def revoke(token_json: str) -> None:
    """Best-effort: tell Google to revoke Claro's access to this account."""
    import requests
    try:
        info = json.loads(token_json)
        token = info.get("refresh_token") or info.get("token")
        if token:
            requests.post("https://oauth2.googleapis.com/revoke", params={"token": token}, timeout=10)
    except Exception as e:
        print(f"[GmailService] Token revoke failed: {e}")


# ─── Reading mail ─────────────────────────────────────────────────────────────

class _HTMLText(HTMLParser):
    """Turns an HTML email into readable text: drops scripts, styles and hidden
    elements, keeps line breaks at block tags. Claro shows bodies as plain text
    and sends them to the AI as text, so no markup from a sender ever runs."""
    BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote", "hr"}
    SKIP = {"script", "style", "head", "title", "noscript", "template", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: List[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        style = (dict(attrs).get("style") or "").replace(" ", "").lower()
        if tag in self.SKIP or "display:none" in style:
            self.skip_depth += 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip_depth:
            self.out.append(data)


def html_to_text(html: str) -> str:
    parser = _HTMLText()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        return re.sub(r"<[^>]+>", " ", html)
    text = "".join(parser.out).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _decode(data: str) -> str:
    try:
        return base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
    except Exception:
        return ""


def parse_email_body(payload: Dict[str, Any]) -> str:
    """The message's text: its text/plain part, else its HTML part turned into text.

    Many marketing emails put only a stub like "Please enable HTML" in the plain part,
    so a short plain part loses to a much longer HTML version."""
    plain, html = _find_bodies(payload)
    plain = plain.strip()
    html_text = html_to_text(html) if html else ""
    if plain and not (html_text and len(plain) < 200 and len(html_text) > 2 * len(plain)):
        return plain
    return html_text or plain


def _find_bodies(payload: Dict[str, Any]) -> tuple:
    mime_type = payload.get('mimeType', '')
    data = payload.get('body', {}).get('data')
    if 'parts' not in payload:
        if not data:
            return "", ""
        text = _decode(data)
        if mime_type == 'text/html' or (not mime_type and re.search(r"<(html|body|div|p|table|br)\b", text, re.I)):
            return "", text
        return text, ""
    plain = html = ""
    for part in payload['parts']:
        if part.get('filename'):          # attachments are not the body
            continue
        p_plain, p_html = _find_bodies(part)
        plain = plain or p_plain
        html = html or p_html
        if plain and html:
            break
    return plain, html


def _clean_sender(value: str) -> str:
    """'"hirist.com" <info@hirist.com>' -> 'hirist.com <info@hirist.com>' (for display;
    the address in <> is what replies use)."""
    name, addr = parseaddr(value or "")
    name = name.strip().strip('"').strip()
    if not addr:
        return value or "Unknown Sender"
    return f"{name} <{addr}>" if name and name != addr else addr


def _parse_message(detail: Dict[str, Any]) -> Dict[str, Any]:
    headers = _header_map(detail)
    snippet = html_lib.unescape(detail.get("snippet", ""))   # Gmail sends snippets HTML-escaped
    return {
        "id": detail["id"],
        "threadId": detail.get("threadId", ""),
        "subject": headers.get("subject", "No Subject"),
        "sender": _clean_sender(headers.get("from", "")),
        "recipient": headers.get("to", ""),
        "date": headers.get("date", ""),
        "snippet": snippet,
        "body": parse_email_body(detail.get("payload", {})) or snippet,
    }


def get_latest_emails(db: Session, user: User, max_results: int = 15) -> List[Dict[str, Any]]:
    """Latest inbox messages for this user (the demo mailbox for demo visitors)."""
    if user.is_demo:
        return MOCK_EMAILS[:max_results]
    service = gmail_service_for(db, user)
    listing = _call(service.users().messages().list(userId="me", q="label:INBOX", maxResults=max_results))
    parsed = []
    for msg in listing.get("messages", []):
        try:
            parsed.append(_parse_message(_call(service.users().messages().get(userId="me", id=msg["id"], format="full"))))
        except GmailAuthError:
            raise
        except Exception as e:
            print(f"[GmailService] Skipped a message that failed to load: {type(e).__name__}")
    return parsed


# ─── Extra fetching for the search index (RAG) ────────────────────────────────

MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024   # skip PDFs larger than 5 MB
MAX_ATTACHMENTS_PER_EMAIL = 3


def _header_map(msg_detail: Dict[str, Any]) -> Dict[str, str]:
    headers = msg_detail.get('payload', {}).get('headers', [])
    return {h.get('name', '').lower(): h.get('value', '') for h in headers}


def _iter_parts(payload: Dict[str, Any]):
    """Yield every MIME part of a message, depth first."""
    yield payload
    for part in payload.get('parts', []) or []:
        yield from _iter_parts(part)


def _pdf_attachments(service, msg_id: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Download PDF attachments of one message and extract their text page by page."""
    from app.rag.pdf_text import extract_pdf_pages  # local import keeps Gmail code light

    found = []
    for part in _iter_parts(payload):
        filename = part.get('filename') or ''
        body = part.get('body', {}) or {}
        is_pdf = part.get('mimeType') == 'application/pdf' or filename.lower().endswith('.pdf')
        if not (filename and is_pdf and body.get('attachmentId')):
            continue
        if body.get('size', 0) > MAX_ATTACHMENT_BYTES:
            continue
        try:
            att = service.users().messages().attachments().get(
                userId='me', messageId=msg_id, id=body['attachmentId']
            ).execute()
            pdf_bytes = base64.urlsafe_b64decode(att.get('data', ''))
            pages = extract_pdf_pages(pdf_bytes)
            if any(p.strip() for p in pages):
                found.append({"filename": filename, "pages": pages,
                              "size_bytes": body.get('size') or len(pdf_bytes)})
        except Exception as e:
            print(f"[GmailService] Could not read attachment {filename}: {e}")
        if len(found) >= MAX_ATTACHMENTS_PER_EMAIL:
            break
    return found


def fetch_messages_for_index(db: Session, user: User, query: str, max_results: int = 100) -> List[Dict[str, Any]]:
    """
    Messages matching a Gmail search query, with PDF attachment text.
    Used by "Sync for search", e.g. query='label:INBOX' or query='label:SENT'.
    """
    service = gmail_service_for(db, user)
    messages: List[Dict[str, Any]] = []
    page_token = None
    while len(messages) < max_results:
        resp = _call(service.users().messages().list(
            userId="me", q=query, maxResults=min(100, max_results - len(messages)), pageToken=page_token,
        ))
        messages.extend(resp.get("messages", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    parsed = []
    for msg in messages[:max_results]:
        try:
            detail = _call(service.users().messages().get(userId="me", id=msg["id"], format="full"))
            data = _parse_message(detail)
            data["attachments"] = _pdf_attachments(service, msg["id"], detail.get("payload", {}))
            parsed.append(data)
        except GmailAuthError:
            raise
        except Exception as e:
            print(f"[GmailService] Skipped a message that failed to load: {type(e).__name__}")
    return parsed


# ─── Writing mail ─────────────────────────────────────────────────────────────

def _raw_message(to_email: str, subject: str, body_text: str, thread_id: Optional[str]) -> Dict[str, Any]:
    message = MIMEText(body_text)
    message["to"] = to_email
    message["subject"] = subject
    raw = {"raw": base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")}
    if thread_id:
        raw["threadId"] = thread_id
    return raw


def create_gmail_draft(db: Session, user: User, to_email: str, subject: str, body_text: str,
                       thread_id: Optional[str] = None) -> Dict[str, Any]:
    """Save a draft in the user's Gmail. Demo visitors get a pretend draft id."""
    if user.is_demo:
        return {"id": "demo_draft", "message": {"id": "demo_msg"}}
    service = gmail_service_for(db, user)
    return _call(service.users().drafts().create(
        userId="me", body={"message": _raw_message(to_email, subject, body_text, thread_id)}))


def send_gmail_reply(db: Session, user: User, to_email: str, subject: str, body_text: str,
                     thread_id: Optional[str] = None) -> Dict[str, Any]:
    """Send from the user's Gmail. Demo visitors' sends are pretend and go nowhere."""
    if user.is_demo:
        return {"id": "demo_sent"}
    service = gmail_service_for(db, user)
    return _call(service.users().messages().send(
        userId="me", body=_raw_message(to_email, subject, body_text, thread_id)))
