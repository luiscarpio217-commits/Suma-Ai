"""Every extraction requires explicit user confirmation."""

import struct
import zlib
from decimal import Decimal

import pytest
from sqlalchemy import func

from app.config import settings
from app.models import JournalLine, Receipt, ReceiptStatus, Transaction
from app.routers import capture as capture_router
from app.services import categorize


def png_bytes(size=8):
    rows = b"".join(b"\x00" + b"\xf0\xa2\x27" * size for _ in range(size))

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data))
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


@pytest.fixture()
def uploads(monkeypatch, tmp_path):
    from app.services import budget
    monkeypatch.setattr(budget, "configured", lambda: True)
    monkeypatch.setattr(settings, "extraction_daily_limit", 10)
    """No real AI calls (even if a developer's .env has a key) and a throwaway
    upload folder."""
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    return tmp_path


def send(client, data, name="receipt.jpg"):
    return client.post("/api/capture/photo", files={"file": (name, data, "image/jpeg")})


def ledger_balances(db):
    debit = db.query(func.coalesce(func.sum(JournalLine.debit), 0)).scalar()
    credit = db.query(func.coalesce(func.sum(JournalLine.credit), 0)).scalar()
    return Decimal(debit) == Decimal(credit)


def test_photo_without_ai_waits_for_review(client, db, uploads):
    r = send(client, png_bytes(), "IMG_2231.png")
    assert r.status_code == 200
    body = r.json()
    assert body["auto_posted"] is False and body["transaction_id"] is None

    receipt = db.get(Receipt, body["receipt_id"])
    assert receipt.status == ReceiptStatus.needs_review
    assert [p.suffix for p in uploads.iterdir()] == [".png"]

    queue = client.get("/api/review").json()
    assert [(i["receipt_id"], i["has_image"]) for i in queue] == [(receipt.id, True)]
    image = client.get(f"/api/review/{receipt.id}/image")
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/png")


def test_saved_extension_comes_from_the_bytes_not_the_name(client, uploads):
    assert send(client, png_bytes(), "receipt.html").status_code == 200
    assert send(client, JPEG, "photo").status_code == 200
    assert sorted(p.suffix for p in uploads.iterdir()) == [".jpg", ".png"]


@pytest.mark.parametrize(
    "data",
    [
        b"<html><script>alert(1)</script></html>",
        b"GIF89a" + b"\x00" * 32,  # a real image, but not one we accept
        b"",
    ],
)
def test_anything_but_a_jpeg_or_png_is_refused(client, db, uploads, data):
    assert send(client, data).status_code == 415
    assert db.query(Receipt).count() == 0
    assert list(uploads.iterdir()) == []


def test_oversized_photo_is_refused(client, db, uploads, monkeypatch):
    monkeypatch.setattr(capture_router, "MAX_PHOTO_BYTES", 100)
    assert send(client, png_bytes(size=64)).status_code == 413
    assert db.query(Receipt).count() == 0
    assert list(uploads.iterdir()) == []


@pytest.mark.parametrize(
    "confidence, code",
    [
        (0.97, "5022"),
        (0.85, "5022"),
        (0.849, "5022"),
        (0.97, "9999"),  # sure, but of a category that doesn't exist
    ],
)
def test_confidence_gate(client, db, uploads, monkeypatch, confidence, code):
    monkeypatch.setattr(
        categorize,
        "extract_from_receipt",
        lambda *a, **k: {
            "merchant": "Home Depot",
            "amount": 84.5,
            "date": "2026-07-20",
            "category_code": code,
            "is_business": True,
            "confidence": confidence,
            "note": "Materiales de trabajo.",
            "ok": True,
        },
    )
    body = send(client, JPEG).json()
    receipt = db.get(Receipt, body["receipt_id"])

    assert body["auto_posted"] is False
    assert body["merchant"] == "Home Depot" and body["amount"] == 84.5
    assert db.query(Transaction).count() == 0
    assert receipt.status == ReceiptStatus.needs_review
    assert ledger_balances(db)


@pytest.mark.parametrize("source", ["voice", "text"])
def test_text_survives_closing_sheet(client, uploads, source):
    result = client.post(
        "/api/capture/text", json={"text": "Recibí un cheque", "source": source}
    ).json()
    (row,) = client.get("/api/review").json()
    assert row["receipt_id"] == result["receipt_id"]
    assert row["source"] == source and not row["has_image"]
    assert row["draft"]["transcript"] == "Recibí un cheque"


def test_incoming_check_requires_explicit_correction(client, db, uploads, monkeypatch):
    monkeypatch.setattr(
        categorize,
        "extract_from_receipt",
        lambda *args: dict(
            ok=True,
            kind="money_in",
            confidence=0.99,
            merchant="Cliente",
            amount=50,
            date=None,
            category_code="4000",
            is_business=True,
            note="",
        ),
    )
    categories = client.get("/api/categories").json()
    ids = {c["code"]: c["id"] for c in categories}
    for correct in [False, True]:
        rid = send(client, JPEG).json()["receipt_id"]
        path = f"/api/review/{rid}/confirm"
        body = dict(amount="50", txn_date="2026-03-01", category_account_id=ids["5009"])
        assert client.post(path, json=body).status_code == 422
        body["kind"] = "money_out"
        assert client.post(path, json=body).status_code == 400
        assert db.get(Receipt, rid).status == ReceiptStatus.needs_review
        if correct:
            body["correct_direction"] = True
        else:
            body.update(kind="money_in", category_account_id=ids["4000"])
        result = client.post(path, json=body)
        assert result.status_code == 200 and result.json()["kind"] == body["kind"]
        assert ledger_balances(db)
