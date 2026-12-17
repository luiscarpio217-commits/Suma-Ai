from datetime import date
from decimal import Decimal

from alembic.config import Config
from alembic import command
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Account, Receipt, TxnKind, LoginSession, AccessLink
from app.seed import seed
from app.services import ledger
from app.recovery import snapshot, verify_copy


def test_rehearse_recovery(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'source.db'}")
    cfg = Config("alembic.ini")
    cfg.attributes["engine"] = engine
    command.upgrade(cfg, "head")
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    image = uploads / "example.jpg"
    image.write_bytes(b"test photo")
    with Session(engine) as db:
        user = seed(db)
        db.add(LoginSession(user_id=user.id, digest="test", expires=1))
        db.add(AccessLink(email="a@example.org", digest="test", expires=1))
        receipt = Receipt(user_id=user.id, file_path=str(image))
        db.add(receipt)
        db.flush()
        txn = ledger.record_transaction(
            db,
            user,
            kind=TxnKind.money_out,
            category_account_id=db.query(Account).filter_by(code="5009").one().id,
            receipt=receipt,
            txn_date=date(2026, 3, 2),
            amount=Decimal("23.89"),
        )
        ledger.void_transaction(db, user, txn.id)
    copy = tmp_path / "recovered"
    snapshot(engine, uploads, copy)
    assert verify_copy(copy) == {"users": 1, "entries": 2, "images": 1}
    with Session(create_engine(f"sqlite:///{copy / 'suma.db'}")) as restored:
        assert (
            restored.query(LoginSession).count()
            == restored.query(AccessLink).count()
            == 0
        )
    with Session(engine) as original:
        assert (
            original.query(LoginSession).count()
            == original.query(AccessLink).count()
            == 1
        )
    with pytest.raises(FileExistsError):
        snapshot(engine, uploads, copy)
    (copy / "uploads/example.jpg").write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        verify_copy(copy)
    image.unlink()
    with pytest.raises(FileNotFoundError):
        snapshot(engine, uploads, tmp_path / "missing")


def test_backup_rejects_unencrypted_target(monkeypatch):
    from app import backup
    from subprocess import CompletedProcess

    monkeypatch.setattr(
        backup.subprocess,
        "run",
        lambda *a, **kw: CompletedProcess([], 0, stdout="suma-backup: local"),
    )
    with pytest.raises(ValueError, match="Encrypted"):
        backup.upload()
