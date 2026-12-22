"""Extract text from a PDF, one string per page."""

import io
from typing import List


def extract_pdf_pages(pdf_bytes: bytes, max_pages: int = 30) -> List[str]:
    """Return the text of each page (empty string for pages with no text layer)."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages = []
    for page in reader.pages[:max_pages]:
        try:
            pages.append((page.extract_text() or "").strip())
        except Exception:
            pages.append("")
    return pages
