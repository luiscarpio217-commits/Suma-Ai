import csv
from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO
import json
from zipfile import ZipFile

from app.config import settings
from app.models import Account, Identity, Receipt, TxnKind, User
from app.services import ledger


def test_export_reconciles_and_escapes(client, db, user):
    for code, amount in [
        ("4000", "42.03"),
        ("5009", "0.02"),
        ("5009", "0.01"),
        ("5009", "100"),
    ]:
        txn = ledger.record_transaction(
            db,
            user,
            kind=TxnKind.money_in if code == "4000" else TxnKind.money_out,
            amount=Decimal(amount),
            txn_date=date(2026, 2, 1),
            is_business=True,
            counterparty=" =2+2",
            category_account_id=db.query(Account).filter_by(code=code).one().id,
        )
    ledger.void_transaction(db, user, txn.id)
    result = client.get("/api/export/schedule-c.csv?year=2026")
    assert result.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(StringIO(result.text)))
    assert [r[-1] for r in rows[-4:]] == ["42.03", "0.03", "0.03", "42.00"]
    txns = list(
        csv.reader(StringIO(client.get("/api/export/transactions.csv?year=2026").text))
    )
    assert txns[1][2] == "' =2+2"
    assert txns[-1][7] == "voided"
    assert client.get("/api/export/transactions.csv?year=9999").status_code == 422


def test_private_copy(client, db, user, tmp_path, monkeypatch):
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    monkeypatch.setattr(settings, "upload_dir", str(uploads))
    photo = uploads / "one.jpg"
    photo.write_bytes(b"synthetic")
    foreign = User(name="unrelated")
    db.add(foreign)
    db.flush()
    db.add_all(
        [
            Identity(user_id=user.id, email="a@example.org", password_hash="excluded"),
            Receipt(user_id=user.id, file_path=str(photo)),
            Receipt(user_id=user.id, file_path="", raw_text="texto"),
            Receipt(user_id=foreign.id, file_path="", raw_text="private-other"),
        ]
    )
    db.commit()
    res = client.get("/api/export/account.zip")
    assert res.status_code == 200 and res.headers["cache-control"] == "no-store"
    with ZipFile(BytesIO(res.content)) as archive:
        raw = archive.read("account.json").decode()
        assert (
            "private-other" not in raw
            and "excluded" not in raw
            and str(tmp_path) not in raw
        )
        data = json.loads(raw)
        assert data["email"] == "a@example.org" and len(data["receipts"]) == 2
        assert archive.read(data["receipts"][0]["image"]) == b"synthetic"
    photo.unlink()
    photo.symlink_to(tmp_path / "outside.jpg")
    (tmp_path / "outside.jpg").write_bytes(b"outside")
    assert client.get("/api/export/account.zip").status_code == 409
