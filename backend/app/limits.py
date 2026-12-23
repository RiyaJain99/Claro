"""
Small in-memory rate limits, so a shared demo link can't burn through the
Groq key's quota or create thousands of demo accounts.
Per process; fine for a single-container deployment.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException

_hits = defaultdict(deque)
_lock = threading.Lock()


def check(key: str, limit: int, window_seconds: int, message: str) -> None:
    now = time.monotonic()
    with _lock:
        hits = _hits[key]
        while hits and now - hits[0] > window_seconds:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(status_code=429, detail=message)
        hits.append(now)


def llm_call(user_id: int, limit: int = 60, window_seconds: int = 600) -> None:
    """At most `limit` AI calls per user per window (classify, drafts, answers)."""
    check(f"llm:{user_id}", limit, window_seconds,
          "Too many AI requests in a short time. Please wait a few minutes.")
