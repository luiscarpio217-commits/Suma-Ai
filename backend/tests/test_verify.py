from datetime import date
from decimal import Decimal
import json
from pathlib import Path

import pytest

from app.models import Account, JournalEntry, JournalLine, TxnKind, User
from app.services import ledger


def post(db, user, code, amount, kind):
    category = db.query(Account).filter_by(user_id=user.id, code=code).one()
    return ledger.record_transaction(
        db,
        user,
        kind=kind,
        txn_date=date(2026, 1, 2),
        amount=Decimal(amount),
        category_account_id=category.id,
        is_business=True,
    )


def test_verified_golden_and_foreign_entry(client, db, user):
    post(db, user, "4000", "100.01", TxnKind.money_in)
    cost = post(db, user, "5009", "12.66", TxnKind.money_out)
    ledger.void_transaction(db, user, cost.id)
    foreign = User(name="other")
    db.add(foreign)
    db.flush()
    db.add(JournalEntry(user_id=foreign.id, entry_date=date.today()))
    db.commit()
    expected = json.loads((Path(__file__).parent / "golden/verified.json").read_text())
    assert client.get("/api/ledger/verify").json() == expected


@pytest.mark.parametrize(
    "issue", ["amount", "unbalanced", "mirror", "missing_link", "orphan"]
)
def test_detect_drift_and_refuse_reports(client, db, user, issue):
    txn = post(db, user, "5009", "12.66", TxnKind.money_out)
    ledger.void_transaction(db, user, txn.id)
    if issue == "amount":
        txn.amount = Decimal("10")
    elif issue == "missing_link":
        txn.voided_by_entry_id = None
    elif issue == "orphan":
        db.add(JournalEntry(user_id=user.id, entry_date=date.today()))
    else:
        lines = db.query(JournalLine).filter_by(entry_id=txn.voided_by_entry_id).all()
        lines[0].credit += 1
        if issue == "mirror":
            lines[1].debit += 1
    db.commit()
    result = client.get("/api/ledger/verify").json()
    assert not result["ok"] and result["errors"]
    for path in (
        "dashboard",
        "tax-card",
        "history",
        "export/schedule-c.csv",
        "export/transactions.csv",
    ):
        assert client.get("/api/" + path).status_code == 409


def test_no_fractional_cents(db, user):
    with pytest.raises(ValueError):
        post(db, user, "4000", "0.001", TxnKind.money_in)
    assert db.query(JournalLine).count() == 0
