"""Calendar fixtures follow the dated IRS release. Percentages below are synthetic."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import Account, TxnKind
from app.services import ledger, tax_card


def cat(db, user, code):
    return db.query(Account).filter_by(user_id=user.id, code=code).one()


def earned(db, user, day, amount):
    return ledger.record_transaction(
        db,
        user,
        kind=TxnKind.money_in,
        txn_date=day,
        amount=Decimal(amount),
        category_account_id=cat(db, user, "4000").id,
        is_business=True,
    )


def spent(db, user, day, amount):
    return ledger.record_transaction(
        db,
        user,
        kind=TxnKind.money_out,
        txn_date=day,
        amount=Decimal(amount),
        category_account_id=cat(db, user, "5022").id,
        is_business=True,
    )


@pytest.mark.parametrize(
    "today,due,months",
    [
        ("2026-01-16", "2026-04-15", (1, 3)),
        ("2026-04-15", "2026-04-15", (1, 3)),
        ("2026-04-16", "2026-06-15", (4, 5)),
        ("2026-06-15", "2026-06-15", (4, 5)),
        ("2026-06-16", "2026-09-15", (6, 8)),
        ("2026-09-15", "2026-09-15", (6, 8)),
        ("2026-09-16", "2027-01-15", (9, 12)),
        ("2027-01-01", "2027-01-15", (9, 12)),
        ("2027-01-15", "2027-01-15", (9, 12)),
    ],
)
def test_next_payment(today, due, months):
    p = tax_card.next_payment(date.fromisoformat(today))
    assert (p.due.isoformat(), p.tax_year, (p.first_month, p.last_month)) == (
        due,
        2026,
        months,
    )


def test_never_guess_an_unpublished_date():
    assert tax_card.next_payment(date(2024, 12, 31)) is None
    assert tax_card.next_payment(date(2027, 1, 16)) is None
    assert tax_card.next_payment(date(2028, 1, 15)) is None


def test_no_assumed_tax_percentage(db, user):
    earned(db, user, date(2026, 3, 1), "100")
    assert ledger.month_summary(db, user, 2026, 3)["tax_set_aside"] is None
    assert tax_card.tax_card(db, user, date(2026, 3, 31))["set_aside"] is None


def test_total_adds_each_month_as_shown_so_a_loss_month_adds_zero(db, user):
    user.tax_set_aside_pct = 0.25
    earned(db, user, date(2026, 8, 20), "5000")  # August belongs to the Sep 15 payment
    earned(db, user, date(2026, 9, 5), "1000")
    spent(db, user, date(2026, 9, 6), "200")  # September: 25% of 800 = 200
    spent(db, user, date(2026, 10, 2), "1000")  # October: a loss, shown as 0
    earned(db, user, date(2026, 11, 3), "400")  # November: 25% of 400 = 100
    earned(db, user, date(2026, 12, 1), "800")  # December hasn't happened yet
    card = tax_card.tax_card(db, user, date(2026, 11, 10))
    assert card["due_date"] == date(2027, 1, 15)
    assert (card["period_start"], card["period_end"]) == (
        date(2026, 9, 1),
        date(2026, 12, 31),
    )
    assert card["set_aside"] == 300.0  # not 25% of the three months' net (50.0)
    shown = [
        ledger.month_summary(db, user, 2026, m)["tax_set_aside"] for m in (9, 10, 11)
    ]
    assert shown == [200.0, 0.0, 100.0]


def test_early_january_still_counts_the_whole_previous_period(db, user):
    user.tax_set_aside_pct = 0.25
    for month in (9, 10, 11, 12):
        earned(db, user, date(2026, month, 15), "100")  # 25.00 each
    earned(db, user, date(2027, 1, 3), "999")  # belongs to the April payment
    card = tax_card.tax_card(db, user, date(2027, 1, 10))
    assert card["due_date"] == date(2027, 1, 15)
    assert card["set_aside"] == 100.0


def test_undone_entries_dont_count(db, user):
    user.tax_set_aside_pct = 0.25
    earned(db, user, date(2026, 4, 20), "400")
    undone = earned(db, user, date(2026, 5, 2), "4000")
    ledger.void_transaction(db, user, undone.id)
    card = tax_card.tax_card(db, user, date(2026, 5, 31))
    assert (card["period_start"], card["period_end"]) == (
        date(2026, 4, 1),
        date(2026, 5, 31),
    )
    assert card["set_aside"] == 100.0


def test_tax_card_endpoint(client, db, user):
    body = client.get("/api/tax-card").json()
    expected = tax_card.next_payment(date.today())
    if expected is None:
        assert body is None
        return
    assert body["due_date"] == expected.due.isoformat()
    assert (
        body["period_start"]
        == date(expected.tax_year, expected.first_month, 1).isoformat()
    )
    assert body["set_aside"] is None


def test_prior_year_and_adjusted_deadline():
    assert tax_card.next_payment(date(2025,6,15)).due==date(2025,6,16)
    assert tax_card.next_payment(date(2026,1,1)).due==date(2026,1,15)
