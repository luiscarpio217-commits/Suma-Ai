"""Private beta invitations and recovery share a single-use email challenge."""

from email.message import EmailMessage
import logging
import secrets
import smtplib
import ssl
import time
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
)
from pydantic import BaseModel, EmailStr, Field, SecretStr
from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from .deps import COOKIE, digest, current_user
from ..config import settings
from ..database import get_db
from ..models import Closure, AccessLink, AuthLimit, Identity, LoginSession, User
from ..seed import seed_accounts

router = APIRouter(prefix="/api/auth")
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe())
SESSION_SECONDS = 12 * 3600


class EmailRequest(BaseModel):
    email: EmailStr
    locale: Literal["en", "es"] = "en"


class Login(EmailRequest):
    password: SecretStr = Field(min_length=12, max_length=256)


class Complete(BaseModel):
    password: SecretStr = Field(min_length=12, max_length=256)
    token: SecretStr = Field(min_length=40, max_length=64)
    locale: Literal["en", "es"] = "en"


def throttle(db, request, action, subject, maximum):
    now = int(time.time())
    db.execute(delete(AuthLimit).where(AuthLimit.expires <= now))
    db.execute(delete(LoginSession).where(LoginSession.expires <= now))
    db.execute(delete(AccessLink).where(AccessLink.expires <= now))
    for value, limit in [(request.client.host, 40), (subject, maximum)]:
        bucket = digest(f"{action}/{value}/{now // 900}")
        stmt = insert(AuthLimit).values(bucket=bucket, count=1, expires=now + 900)
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=["bucket"], set_={"count": AuthLimit.count + 1}
            )
        )
        if db.get(AuthLimit, bucket, populate_existing=True).count > limit:
            db.commit()
            raise HTTPException(429)
    db.commit()


def send_link(email, token, locale):
    # Fragment never reaches proxy access logs. Only use the configured origin.
    if not settings.public_url.startswith("https://") or not settings.smtp_host:
        logging.error("Account mail is not configured")
        return
    try:
        msg = EmailMessage()
        msg["Subject"] = "Suma"
        msg["From"] = settings.mail_from
        msg["To"] = email
        from pathlib import Path
        import json

        path = (
            Path(__file__).resolve().parents[3]
            / "frontend"
            / "locales"
            / f"{locale}.json"
        )
        intro = json.loads(path.read_text(encoding="utf8"))["mail_intro"]
        msg.set_content(
            f"{intro}\n\n{settings.public_url.rstrip('/')}/#access={token}&lang={locale}"
        )
        with smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=15,
            context=ssl.create_default_context(),
        ) as smtp:
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    except (OSError, ValueError, smtplib.SMTPException):
        logging.error("Account email delivery failed")


@router.post("/link")
def link(
    body: EmailRequest,
    request: Request,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    email = body.email.lower()
    throttle(db, request, "link", email, 5)
    if db.query(Closure).filter_by(email_digest=digest(email)).first():
        return {"ok": True}
    if email in {v.strip().lower() for v in settings.beta_emails.split(",")} or db.get(
        Identity, email
    ):
        raw = secrets.token_urlsafe(32)
        db.merge(
            AccessLink(email=email, digest=digest(raw), expires=int(time.time()) + 900)
        )
        db.commit()
        tasks.add_task(send_link, email, raw, body.locale)
    return {"ok": True}


def start(db, user_id, response, request):
    raw = secrets.token_urlsafe(32)
    db.execute(
        delete(LoginSession).where(
            LoginSession.digest == digest(request.cookies.get(COOKIE, ""))
        )
    )
    db.add(
        LoginSession(
            digest=digest(raw),
            user_id=user_id,
            expires=int(time.time()) + SESSION_SECONDS,
        )
    )
    db.commit()
    response.set_cookie(
        COOKIE,
        raw,
        max_age=SESSION_SECONDS,
        secure=True,
        httponly=True,
        samesite="strict",
    )
    return {"ok": True}


@router.post("/set-password")
def complete(
    body: Complete, request: Request, response: Response, db: Session = Depends(get_db)
):
    throttle(db, request, "complete", "all", 100)
    email = db.scalar(
        delete(AccessLink)
        .where(
            AccessLink.digest == digest(body.token.get_secret_value()),
            AccessLink.expires > time.time(),
        )
        .returning(AccessLink.email)
    )
    if not email or db.query(Closure).filter_by(email_digest=digest(email)).first():
        raise HTTPException(400)
    identity = db.get(Identity, email)
    password_hash = hasher.hash(body.password.get_secret_value())
    if identity:
        db.execute(delete(LoginSession).where(LoginSession.user_id == identity.user_id))
        identity.password_hash = password_hash
    else:
        user = User(name="Suma", locale=body.locale)
        db.add(user)
        db.flush()
        seed_accounts(db, user)
        identity = Identity(email=email, user_id=user.id, password_hash=password_hash)
        db.add(identity)
    return start(db, identity.user_id, response, request)


@router.post("/login")
def login(
    body: Login, request: Request, response: Response, db: Session = Depends(get_db)
):
    email = body.email.lower()
    throttle(db, request, "login", email, 10)
    identity = db.get(Identity, email)
    try:
        verified_hash = identity.password_hash if identity else dummy
        hasher.verify(verified_hash, body.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(401) from None
    if not identity:
        raise HTTPException(401)
    # Recheck after hashing under a write lock so a concurrent reset wins.
    db.execute(delete(LoginSession).where(LoginSession.expires <= time.time()))
    fresh = db.get(Identity, email, populate_existing=True)
    if not fresh or fresh.password_hash != verified_hash:
        raise HTTPException(401)
    if "locale" in body.model_fields_set:
        db.get(User, identity.user_id).locale = body.locale
    return start(db, identity.user_id, response, request)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "locale": user.locale}


class LanguageChoice(BaseModel):
    locale: Literal["en", "es"]


@router.patch("/locale")
def set_locale(
    body: LanguageChoice,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    user.locale = body.locale
    db.commit()
    return {"locale": user.locale}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    db.execute(
        delete(LoginSession).where(
            LoginSession.digest == digest(request.cookies.get(COOKIE, ""))
        )
    )
    db.commit()
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
    return {"ok": True}


class Close(BaseModel):
    password: SecretStr = Field(min_length=12, max_length=256)


@router.post("/close")
def close(
    body: Close,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    owner = user.id
    throttle(db, request, "close", str(owner), 5)
    identity = db.query(Identity).filter_by(user_id=owner).one_or_none()
    if not identity:
        raise HTTPException(403)
    email, encoded = identity.email, identity.password_hash
    try:
        hasher.verify(encoded, body.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(403) from None
    claimed = db.execute(
        delete(Identity).where(
            Identity.user_id == owner, Identity.password_hash == encoded
        )
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(409)
    db.execute(delete(LoginSession).where(LoginSession.user_id == owner))
    db.execute(delete(AccessLink).where(AccessLink.email == email))
    db.add(Closure(user_id=owner, email_digest=digest(email)))
    db.commit()
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
    return {"ok": True}
