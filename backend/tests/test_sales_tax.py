from decimal import Decimal
from uuid import uuid4

import pytest

from app.models import Account, JournalLine, AccountType, Transaction


def test_collected_sales_tax_never_becomes_income(client, db, user):
    body = dict(
        submission_id=str(uuid4()),
        txn_date="2026-08-01",
        amount="108.25",
        sales_tax="8.25",
        kind="money_in",
        is_business=True,
        category_account_id=db.query(Account).filter_by(code="4000").one().id,
    )
    original = client.post("/api/transactions", json=body).json()
    assert Decimal(original["sales_tax"]) == Decimal("8.25")
    dashboard = client.get("/api/dashboard?year=2026&month=8").json()
    assert dashboard["business_profit"] == dashboard["money_in"] == 100
    assert dashboard["sales_tax_collected"] == 8.25
    assert (
        "Gross receipts,100.00"
        in client.get("/api/export/schedule-c.csv?year=2026").text
    )
    assert client.get("/api/ledger/verify").json()["cash_change"] == "108.25"
    body["sales_tax"] = "7.25"
    corrected = client.post(
        f"/api/transactions/{original['id']}/correct", json=body
    ).json()
    assert corrected["id"] != original["id"]
    assert client.get("/api/dashboard?year=2026&month=8").json()["money_in"] == 101
    assert client.post(f"/api/transactions/{corrected['id']}/void").status_code == 200
    assert client.get("/api/ledger/verify").json()["cash_change"] == "0.00"
    liability = db.query(Account).filter_by(type=AccountType.liability).one()
    lines = db.query(JournalLine).filter_by(account_id=liability.id).all()
    assert len(lines) == 4 and sum(line.debit - line.credit for line in lines) == 0


@pytest.mark.parametrize(
    "kind,tax,business",
    [
        ("money_out", "1", True),
        ("money_in", "1", False),
        ("money_in", "20", True),
        ("money_in", "-1", True),
    ],
)
def test_invalid_split_posts_nothing(client, db, user, kind, tax, business):
    code = "4000" if kind == "money_in" else "5009"
    body = dict(
        submission_id=str(uuid4()),
        txn_date="2026-08-01",
        amount="20",
        sales_tax=tax,
        kind=kind,
        is_business=business,
        category_account_id=db.query(Account).filter_by(code=code).one().id,
    )
    assert client.post("/api/transactions", json=body).status_code in (400, 422)
    assert db.query(Transaction).count() == db.query(JournalLine).count() == 0
