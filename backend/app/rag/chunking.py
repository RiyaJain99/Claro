"""
CHUNKING - split emails and attachment pages into searchable pieces.

WHY CHUNK AT ALL?
A long email or PDF covers several topics. If it were one vector, its
meaning would be an average of all of them and match nothing well. Small
chunks (~700 characters, about a paragraph or two) keep each vector focused.

CONTEXT HEADERS:
Each chunk starts with a short header ("Email from X, subject Y, date Z").
A paragraph like "It was due on Aug 1" is useless alone; with the header,
both keyword search and the LLM know which invoice it is about.
"""

import html
import re
from dataclasses import dataclass, field
from typing import List

MAX_CHARS = 700


@dataclass
class Chunk:
    email_id: str
    source_type: str          # email | sent | attachment
    text: str                 # header + content, what gets embedded and searched
    content: str              # content only, what is shown to the user
    attachment_name: str = ""
    page: int = 0
    index: int = 0
    meta: dict = field(default_factory=dict)

    @property
    def chunk_id(self) -> str:
        if self.source_type == "attachment":
            return f"{self.email_id}:att:{self.attachment_name}:{self.page}:{self.index}"
        return f"{self.email_id}:{self.source_type}:{self.index}"


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t\r\f\v]+")


def clean_text(text: str) -> str:
    """Strip HTML tags and collapse whitespace, keeping paragraph breaks."""
    if not text:
        return ""
    if "<" in text and ">" in text:
        text = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", text)
        text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    lines = [_WS_RE.sub(" ", line).strip() for line in text.splitlines()]
    out, blank = [], 0
    for line in lines:
        if line:
            out.append(line)
            blank = 0
        else:
            blank += 1
            if blank == 1:
                out.append("")
    return "\n".join(out).strip()


def split_paragraphs(text: str, max_chars: int = MAX_CHARS) -> List[str]:
    """
    Greedy packing of paragraphs into pieces of at most ~max_chars.
    Consecutive pieces overlap by one paragraph so a fact that sits on a
    boundary is still complete in at least one chunk.
    """
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    # Very long paragraphs are cut on sentence boundaries first.
    units: List[str] = []
    for p in paragraphs:
        if len(p) <= max_chars:
            units.append(p)
            continue
        sentence_buf = ""
        for sentence in re.split(r"(?<=[.!?])\s+", p):
            if sentence_buf and len(sentence_buf) + len(sentence) + 1 > max_chars:
                units.append(sentence_buf)
                sentence_buf = sentence
            else:
                sentence_buf = f"{sentence_buf} {sentence}".strip()
        if sentence_buf:
            units.append(sentence_buf)

    pieces: List[str] = []
    current: List[str] = []
    for unit in units:
        if current and sum(len(u) for u in current) + len(unit) > max_chars:
            pieces.append("\n\n".join(current))
            current = [current[-1]] if len(current[-1]) < max_chars // 2 else []
        current.append(unit)
    if current:
        pieces.append("\n\n".join(current))
    return pieces or [""]


def chunk_email(email_id: str, subject: str, sender: str, recipient: str, date: str,
                body: str, source_type: str = "email") -> List[Chunk]:
    """Chunks for one received (source_type='email') or sent (source_type='sent') email."""
    if source_type == "sent":
        header = f"Email you sent to {recipient}. Subject: {subject}. Date: {date}."
    else:
        header = f"Email from {sender}. Subject: {subject}. Date: {date}."
    body_clean = clean_text(body) or clean_text(subject)
    chunks = []
    for i, piece in enumerate(split_paragraphs(body_clean)):
        chunks.append(Chunk(
            email_id=email_id, source_type=source_type,
            text=f"{header}\n{piece}", content=piece, index=i,
        ))
    return chunks


def chunk_attachment(email_id: str, subject: str, sender: str, filename: str,
                     pages: List[str]) -> List[Chunk]:
    """Chunks for one PDF attachment, keeping the page number of each piece."""
    chunks = []
    for page_no, page_text in enumerate(pages, start=1):
        page_clean = clean_text(page_text)
        if not page_clean:
            continue
        header = f"Attachment {filename}, page {page_no}, in the email '{subject}' from {sender}."
        for i, piece in enumerate(split_paragraphs(page_clean)):
            chunks.append(Chunk(
                email_id=email_id, source_type="attachment",
                text=f"{header}\n{piece}", content=piece,
                attachment_name=filename, page=page_no, index=i,
            ))
    return chunks
