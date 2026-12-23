"""
FASTAPI APPLICATION ENTRY POINT

This file is the "spine" of the backend — it:
1. Creates the FastAPI app instance
2. Configures middleware (CORS, etc.)
3. Registers route modules
4. Creates database tables on startup

STARTUP EVENT:
FastAPI's lifespan system runs code before the first request.
We use it to create DB tables — this is a simple alternative to
Alembic migrations (which you'd add for a production app).

CORS (Cross-Origin Resource Sharing):
The frontend on localhost:5173 is a different "origin" than the backend on :8001.
Browsers block cross-origin requests by default for security.
CORS middleware tells the browser: "yes, this frontend is allowed to talk to this backend."
INTERVIEW: "What is CORS and why do you need it?"
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.database import SessionLocal, create_tables
from app.gmail_service import GmailAuthError
from app.routes import auth, health, emails, rag
from app.security import SESSION_SIGNING_KEY, cookies_secure


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run setup before the server starts accepting requests."""
    print("[Startup] Creating database tables...")
    create_tables()
    db = SessionLocal()
    try:
        removed = auth.purge_old_demo_users(db)
        if removed:
            print(f"[Startup] Removed {removed} expired demo sessions.")
    finally:
        db.close()
    print("[Startup] Database ready.")
    yield
    # Code after yield runs on shutdown — good place to close connections


app = FastAPI(
    title="AI Email Agent API",
    description="Gmail-powered AI email assistant with classification and smart replies",
    version="2.0.0",
    lifespan=lifespan
)

# ─── CORS ─────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
        # Extra origins for a deployed frontend, comma-separated, e.g.
        # CORS_ORIGINS=https://claro.vercel.app
        *[o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()],
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Sessions ─────────────────────────────────────────────────────────────────
# Signed, HttpOnly cookie holding only the user id. SameSite=Lax keeps it off
# cross-site POSTs (CSRF) while still letting Google's redirect back sign in.
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SIGNING_KEY,
    session_cookie="claro_session",
    max_age=30 * 24 * 3600,
    same_site="lax",
    https_only=cookies_secure(),
)


@app.exception_handler(GmailAuthError)
async def google_reauth(request: Request, exc: GmailAuthError):
    """Expired or revoked Google access: sign the user out so they can sign in again."""
    request.session.clear()
    return JSONResponse(status_code=401, content={
        "detail": "Your Google sign-in expired. Please sign in again.",
        "code": "google_reauth",
    })

# ─── Routes ───────────────────────────────────────────────────────────────────
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(emails.router)
app.include_router(rag.router)

# ─── Frontend Serving ─────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"

if (FRONTEND_DIR / "dist" / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "dist" / "assets")), name="assets")

@app.get("/favicon.svg", include_in_schema=False)
def favicon():
    path = FRONTEND_DIR / "dist" / "favicon.svg"
    if path.exists():
        return FileResponse(str(path), media_type="image/svg+xml")
    raise HTTPException(status_code=404)


@app.get("/", include_in_schema=False)
def read_root():
    index_path = FRONTEND_DIR / "dist" / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {
        "message": "AI Email Agent Backend v2.0 is running.",
        "docs": "/docs",
        "health": "/health"
    }