"""General federal calendar dates from reviewed, versioned releases only."""

import json
from pathlib import Path
import calendar
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy.orm import Session

from ..models import User
from . import ledger


class Payment(NamedTuple):
    due: date
    tax_year: int
    first_month: int
    last_month: int


def next_payment(today: date) -> Payment | None:
    releases = Path(__file__).resolve().parents[2] / "taxpacks"
    choices = []
    active = {}
    for path in releases.glob("us-*-v*.json"):
        pack = json.loads(path.read_text(encoding="utf8"))
        if date.fromisoformat(pack["effective_from"]) > today:
            continue
        previous = active.get(pack["tax_year"])
        if not previous or previous["version"] < pack["version"]:
            active[pack["tax_year"]] = pack
    for pack in active.values():
        for period in pack["periods"]:
            due = date.fromisoformat(period["due"])
            if due >= today:
                choices.append(
                    Payment(
                        due,
                        pack["tax_year"],
                        period["first_month"],
                        period["last_month"],
                    )
                )
    return min(choices, default=None)


def tax_card(db: Session, user: User, today: date) -> dict | None:
    payment = next_payment(today)
    if payment is None:
        return None
    total = Decimal("0")
    for month in range(payment.first_month, payment.last_month + 1):
        if (payment.tax_year, month) > (today.year, today.month):
            break  # hasn't happened yet
        shown = ledger.month_summary(db, user, payment.tax_year, month)["tax_set_aside"]
        if shown is None:
            total = None
            break
        total += Decimal(str(shown))
    last_day = calendar.monthrange(payment.tax_year, payment.last_month)[1]
    return {
        "due_date": payment.due,
        "period_start": date(payment.tax_year, payment.first_month, 1),
        "period_end": date(payment.tax_year, payment.last_month, last_day),
        "set_aside": float(total.quantize(ledger.TWO)) if total is not None else None,
    }
