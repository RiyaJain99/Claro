"""
AUTH ROUTES - sign in with Google, or try the demo.

- GET  /auth/status          who is signed in (and whether Google sign-in is set up)
- GET  /auth/login           start Google sign-in (OAuth code flow with PKCE)
- GET  /auth/callback        Google sends the user back here
- GET  /auth/demo            start a private demo session on the fictional mailbox
- POST /auth/logout          sign out (a demo visitor's data is deleted)
- POST /auth/delete-account  revoke Claro's Gmail access and delete everything stored

Each person gets their own account row; the browser only holds a signed
session cookie with the user id. Google tokens are stored encrypted.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app import limits
from app.auth import current_user
from app.config import FRONTEND_URL
from app.database import User, delete_user_data, get_db
from app.gmail_service import profile_email, revoke
from app.oauth import create_oauth_flow, gmail_login_available
from app.security import decrypt_token, encrypt_token

router = APIRouter(prefix="/auth", tags=["auth"])

DEMO_MAX_AGE = timedelta(hours=24)


def _to_app(query: str) -> RedirectResponse:
    return RedirectResponse(url=f"{FRONTEND_URL}/?{query}", status_code=303)


def purge_old_demo_users(db: Session) -> int:
    """Demo sessions are throwaway: remove ones older than a day, with all their data."""
    cutoff = datetime.utcnow() - DEMO_MAX_AGE
    old = [u.id for u in db.query(User).filter(User.is_demo.is_(True), User.email.is_(None),
                                                 User.created_at < cutoff).all()]
    for user_id in old:
        delete_user_data(db, user_id)
    if old:
        db.commit()
    return len(old)


@router.get("/status")
def status(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    user = db.query(User).filter(User.id == user_id).first() if user_id else None
    return {
        "authenticated": user is not None,
        "mode": None if user is None else ("demo" if user.is_demo else "gmail"),
        "email": user.email if user is not None and not user.is_demo else None,
        "gmail_login": gmail_login_available(),
    }


@router.get("/login")
def login(request: Request):
    """Send the user to Google's consent page."""
    if not gmail_login_available():
        return _to_app("auth=error&reason=google_not_configured")
    flow = create_oauth_flow()
    authorization_url, state = flow.authorization_url(
        access_type="offline",          # get a refresh token
        include_granted_scopes="true",
        prompt="consent",
    )
    # State and PKCE verifier live in the signed session cookie until Google sends the user back.
    request.session["oauth_state"] = state
    request.session["oauth_verifier"] = flow.code_verifier
    return RedirectResponse(url=authorization_url, status_code=303)


@router.get("/callback")
def callback(request: Request, db: Session = Depends(get_db)):
    """Exchange Google's code for tokens, find or create the user, start their session."""
    state = request.query_params.get("state")
    expected = request.session.pop("oauth_state", None)
    verifier = request.session.pop("oauth_verifier", None)
    if request.query_params.get("error"):
        # e.g. access_denied: the person cancelled, or isn't on the app's test-user list
        return _to_app("auth=error&reason=denied")
    if not state or state != expected or not verifier:
        return _to_app("auth=error&reason=expired")
    code = request.query_params.get("code")
    if not code:
        return _to_app("auth=error&reason=failed")

    try:
        flow = create_oauth_flow(state=state, code_verifier=verifier, autogenerate_code_verifier=False)
        # Pass the code itself (state was checked above). Rebuilding the URL from the request
        # would give http:// behind a hosting proxy, which oauthlib refuses.
        flow.fetch_token(code=code)
        creds = flow.credentials
        email = profile_email(creds)
    except Exception as e:
        print(f"[Auth] Google sign-in failed: {type(e).__name__}")
        return _to_app("auth=error&reason=failed")

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(email=email, is_demo=False)
        db.add(user)
    token_json = creds.to_json()
    if not creds.refresh_token and user.token_encrypted:
        # Google only sends a refresh token on first consent; keep the one we have.
        try:
            import json
            old = json.loads(decrypt_token(user.token_encrypted))
            new = json.loads(token_json)
            new["refresh_token"] = old.get("refresh_token")
            token_json = json.dumps(new)
        except ValueError:
            pass
    user.token_encrypted = encrypt_token(token_json)
    user.last_seen_at = datetime.utcnow()
    db.commit()

    request.session.clear()
    request.session["user_id"] = user.id
    return _to_app("auth=success")


@router.get("/demo")
def demo(request: Request, db: Session = Depends(get_db)):
    """A private demo account on the fictional mailbox, deleted after a day or on sign-out."""
    current_id = request.session.get("user_id")
    current = db.query(User).filter(User.id == current_id).first() if current_id else None
    if current is None or not current.is_demo:
        client = request.client.host if request.client else "unknown"
        limits.check(f"demo:{client}", 20, 3600, "Too many demo sessions from this network. Try again later.")
        purge_old_demo_users(db)
        current = User(is_demo=True)
        db.add(current)
        db.commit()
        request.session.clear()
        request.session["user_id"] = current.id
    return _to_app("auth=success&mode=demo")


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    user = db.query(User).filter(User.id == user_id).first() if user_id else None
    if user is not None and user.is_demo and user.email is None:
        delete_user_data(db, user.id)
        db.commit()
    request.session.clear()
    return {"message": "Signed out."}


@router.post("/delete-account")
def delete_account(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Revoke Claro's Gmail access at Google and delete everything Claro stored for this user."""
    if user.token_encrypted:
        try:
            revoke(decrypt_token(user.token_encrypted))
        except ValueError:
            pass
    delete_user_data(db, user.id)
    db.commit()
    request.session.clear()
    return {"message": "Your account and all stored data were deleted."}
