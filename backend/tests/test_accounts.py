from uuid import uuid4
import secrets
from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import Receipt, User, Account
from app.routers import auth


@pytest.fixture
def visitors(db, user, monkeypatch):
    mails = {}
    monkeypatch.setattr(settings, "beta_emails", "a@example.org,b@example.org")
    monkeypatch.setattr(
        auth, "send_link", lambda email, token, locale: mails.update({email: token})
    )
    app.dependency_overrides[get_db] = lambda: db

    def browser():
        return TestClient(app, base_url="https://testserver", headers={"X-Suma": "1"})

    yield browser, mails
    app.dependency_overrides.clear()


def enroll(client, mails, email):
    password = secrets.token_urlsafe()
    assert client.post("/api/auth/link", json={"email": email}).status_code == 200
    body = {"token": mails[email], "password": password}
    assert client.post("/api/auth/set-password", json=body).status_code == 200
    assert client.post("/api/auth/set-password", json=body).status_code == 400
    return password


def test_invitation_login_reset_logout(visitors, db):
    browser, mails = visitors
    a = browser()
    email = "a@example.org"
    assert a.get("/api/dashboard").status_code == 401
    assert (
        a.post("/api/auth/link", json={"email": "other@example.org"}).status_code == 200
    )
    assert not mails
    old = enroll(a, mails, email)
    b = browser()
    assert (
        b.post("/api/auth/login", json={"email": email, "password": old}).status_code
        == 200
    )
    assert (
        "httponly"
        in b.post("/api/auth/login", json={"email": email, "password": old})
        .headers["set-cookie"]
        .lower()
    )
    enroll(a, mails, email)
    assert b.get("/api/dashboard").status_code == 401
    assert (
        b.post("/api/auth/login", json={"email": email, "password": old}).status_code
        == 401
    )
    assert a.post("/api/auth/logout").status_code == 200
    assert a.get("/api/dashboard").status_code == 401


def test_two_users_cannot_share_data(visitors, db, user):
    browser, mails = visitors
    a, b = browser(), browser()
    enroll(a, mails, "a@example.org")
    enroll(b, mails, "b@example.org")
    cat = next(c for c in a.get("/api/categories").json() if c["type"] == "income")
    owner = db.get(Account, cat["id"]).user_id
    assert owner != user.id and db.query(User).count() == 3
    body = dict(
        submission_id=str(uuid4()),
        amount="17.19",
        kind="money_in",
        txn_date="2026-01-02",
        category_account_id=cat["id"],
        counterparty="Private",
        is_business=True,
    )
    txn = a.post("/api/transactions", json=body).json()["id"]
    receipt = Receipt(user_id=owner, file_path="private.jpg")
    db.add(receipt)
    db.commit()
    assert b.get("/api/transactions").json() == []
    assert b.get("/api/dashboard?year=2026&month=1").json()["money_in"] == 0
    assert b.get("/api/review").json() == []
    assert b.get(f"/api/review/{receipt.id}/image").status_code == 404
    for path in ["transactions", "schedule-c"]:
        result = b.get(f"/api/export/{path}.csv?year=2026")
        assert result.status_code == 200 and "17.19" not in result.text
    for path in [
        f"transactions/{txn}/correct",
        f"transactions/{txn}/void",
        f"review/{receipt.id}/confirm",
        f"review/{receipt.id}/reject",
    ]:
        assert b.post("/api/" + path, json=body).status_code == 404
    assert b.post("/api/transactions", json=body).status_code == 400
    assert a.get("/api/transactions").json()[0]["status"] == "posted"


def test_csrf_and_rate_limit(visitors):
    browser, mails = visitors
    a = browser()
    for _ in range(5):
        assert (
            a.post("/api/auth/link", json={"email": "a@example.org"}).status_code == 200
        )
    assert a.post("/api/auth/link", json={"email": "a@example.org"}).status_code == 429
    a.headers.clear()
    assert a.post("/api/auth/logout").status_code == 403


def test_expiry_and_validation(visitors, db):
    from app.models import AccessLink, LoginSession

    browser, mails = visitors
    a = browser()
    email = "a@example.org"
    enroll(a, mails, email)
    db.query(LoginSession).update({"expires": 0})
    db.commit()
    assert a.get("/api/dashboard").status_code == 401
    a.post("/api/auth/link", json={"email": email})
    db.query(AccessLink).update({"expires": 0})
    db.commit()
    assert (
        a.post(
            "/api/auth/set-password",
            json={"token": mails[email], "password": secrets.token_urlsafe()},
        ).status_code
        == 400
    )
    invalid = secrets.token_hex(4)
    r = a.post("/api/auth/login", json={"email": email, "password": invalid})
    assert r.status_code == 422 and invalid not in r.text


@pytest.mark.parametrize("locale", ["es", "en"])
def test_smtp_message(monkeypatch, locale):
    from unittest.mock import MagicMock

    transport = MagicMock()
    monkeypatch.setattr(auth.smtplib, "SMTP_SSL", transport)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.org")
    monkeypatch.setattr(settings, "mail_from", "suma@example.org")
    monkeypatch.setattr(settings, "public_url", "https://suma.example.org")
    auth.send_link("a@example.org", "synthetic", locale)
    msg = transport.return_value.__enter__.return_value.send_message.call_args.args[0]
    assert (
        f"https://suma.example.org/#access=synthetic&lang={locale}" in msg.get_content()
    )
    assert ("minutos" if locale == "es" else "minutes") in msg.get_content()


def test_close_requires_reauth_and_revokes_access(visitors, db):
    from app.models import Identity, Closure, LoginSession

    browser, mails = visitors
    a, b = browser(), browser()
    email = "a@example.org"
    password = enroll(a, mails, email)
    owner = db.get(Identity, email).user_id
    assert (
        b.post(
            "/api/auth/login", json={"email": email, "password": password}
        ).status_code
        == 200
    )
    a.post("/api/auth/link", json={"email": email})
    pending = mails.pop(email)
    assert (
        a.post(
            "/api/auth/close", json={"password": secrets.token_urlsafe()}
        ).status_code
        == 403
    )
    assert a.get("/api/dashboard").status_code == 200
    assert a.post("/api/auth/close", json={"password": password}).status_code == 200
    assert db.get(Identity, email) is None and db.get(Closure, owner)
    assert not db.query(LoginSession).filter_by(user_id=owner).all()
    assert b.get("/api/dashboard").status_code == 401
    assert (
        b.post(
            "/api/auth/set-password", json={"token": pending, "password": password}
        ).status_code
        == 400
    )
    b.post("/api/auth/link", json={"email": email})
    assert not mails


@pytest.mark.parametrize("choice,expected", [({}, "en"), ({"locale": "es"}, "es")])
def test_signup_language_follows_account(visitors, choice, expected):
    browser, mails = visitors
    a = browser()
    email = "a@example.org"
    password = secrets.token_urlsafe()
    a.post("/api/auth/link", json={"email": email, **choice})
    body = {"token": mails[email], "password": password, **choice}
    assert a.post("/api/auth/set-password", json=body).status_code == 200
    assert a.get("/api/auth/me").json()["locale"] == expected
    b = browser()
    login = {"email": email, "password": password}
    assert b.post("/api/auth/login", json=login).status_code == 200
    assert b.get("/api/auth/me").json()["locale"] == expected
    assert b.patch("/api/auth/locale", json={"locale": "fr"}).status_code == 422
    assert b.get("/api/auth/me").json()["locale"] == expected
    changed = "es" if expected == "en" else "en"
    assert b.patch("/api/auth/locale", json={"locale": changed}).status_code == 200
    assert a.get("/api/auth/me").json()["locale"] == changed
    assert browser().patch("/api/auth/locale", json={"locale": "en"}).status_code == 401


def test_password_reset_preserves_language(visitors):
    browser, mails = visitors
    a = browser()
    enroll(a, mails, "a@example.org")
    a.patch("/api/auth/locale", json={"locale": "es"})
    enroll(a, mails, "a@example.org")
    assert a.get("/api/auth/me").json()["locale"] == "es"
