from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Account, JournalLine, Receipt, Transaction, User
from app.seed import seed
from app.services import review
from app.models import TxnKind


def test_retry_and_new_purchase(client, db, user):
    body = dict(
        amount="15.23",
        txn_date="2026-02-12",
        kind="money_out",
        category_account_id=db.query(Account).filter_by(code="5009").one().id,
    )

    def submit():
        return client.post("/api/transactions", json=body)

    assert submit().status_code == 422
    body["submission_id"] = str(uuid4())
    original = submit().json()
    assert original["id"] == submit().json()["id"]
    body["amount"] = "17.20"
    assert submit().status_code == 409
    assert db.query(Transaction).count() == 1
    assert db.query(JournalLine).count() == 2
    body.update(amount="15.23", submission_id=str(uuid4()))
    assert submit().json()["id"] != original["id"]
    assert db.query(JournalLine).count() == 4


@pytest.mark.parametrize("action", ["reject", "confirm"])
def test_stale_review_cannot_post_twice(tmp_path, action):
    engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db, Session(engine) as other:
        user = seed(db)
        receipt = Receipt(user_id=user.id, file_path="synthetic.jpg")
        db.add(receipt)
        db.commit()
        stale = other.get(Receipt, receipt.id)
        values = dict(
            kind=TxnKind.money_out, amount=Decimal("8.12"),
            txn_date=date.today(),
            category_account_id=db.query(Account).filter_by(code="5009").one().id,
        )
        if action == "confirm":
            review.confirm_receipt(db, user, receipt.id, **values)
        else:
            review.reject_receipt(db, user, receipt.id)
        with pytest.raises(review.AlreadyHandled):
            review.confirm_receipt(other, other.get(User, user.id), stale.id, **values)
        other.rollback()
        assert db.query(Transaction).count() == int(action == "confirm")
        assert db.query(JournalLine).count() == 2 * int(action == "confirm")
