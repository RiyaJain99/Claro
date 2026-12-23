"""
AUTH DEPENDENCY - who is making this request?

The session cookie (signed with SECRET_KEY, see app/security.py) holds the
user's id. current_user loads that user and tags the request's database
session with it, which is what every per-user query filters on.
"""

from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import User, get_db


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    user = db.query(User).filter(User.id == user_id).first() if user_id else None
    if user is None:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Not signed in.")
    db.info["user_id"] = user.id
    now = datetime.utcnow()
    if not user.last_seen_at or now - user.last_seen_at > timedelta(minutes=10):
        user.last_seen_at = now
        db.commit()
    return user
