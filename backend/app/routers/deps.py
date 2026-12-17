import hashlib
import time

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import LoginSession, User

COOKIE = "__Host-suma"


def digest(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    session = db.get(LoginSession, digest(request.cookies.get(COOKIE, "")))
    if session and session.expires > time.time():
        user = db.get(User, session.user_id)
        if user:
            return user
    raise HTTPException(401)


def verified_user(db: Session = Depends(get_db), user: User = Depends(current_user)):
    from ..services.verify import verify
    if not verify(db, user)["ok"]:
        import logging
        logging.error("ledger_verification_failed")
        raise HTTPException(409, "Ledger verification failed")
    return user
