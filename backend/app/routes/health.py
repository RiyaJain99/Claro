import time

from fastapi import APIRouter

router = APIRouter(tags=["health"])

_ai_cache = {"at": 0.0, "result": None}


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/health/ai")
def health_ai():
    """Whether the Groq key and model work (one tiny call, cached for 5 minutes)."""
    from app.ai import check_groq
    if _ai_cache["result"] is None or time.monotonic() - _ai_cache["at"] > 300:
        _ai_cache["result"] = check_groq()
        _ai_cache["at"] = time.monotonic()
    return _ai_cache["result"]
