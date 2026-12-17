"""Reconcile one owner's cash-basis transactions to immutable journal lines."""

from collections import Counter
from decimal import Decimal

from sqlalchemy.orm import Session, selectinload

from ..models import (
    Account,
    AccountType,
    EntrySource,
    JournalEntry,
    Receipt,
    Transaction,
    TxnKind,
    TxnStatus,
    User,
)


def verify(db: Session, user: User):
    # sqlite3 legacy mode doesn't start a read transaction for SELECT.
    # Keep verification and the report that follows in the same snapshot.
    conn = db.connection()
    if (
        conn.dialect.name == "sqlite"
        and not conn.connection.driver_connection.in_transaction
    ):
        conn.exec_driver_sql("BEGIN")
    accounts = {a.id: a for a in db.query(Account).filter_by(user_id=user.id)}
    cash = next(
        (
            a.id
            for a in accounts.values()
            if a.code == "1000" and a.type == AccountType.asset
        ),
        None,
    )
    liability = next(
        (
            a.id
            for a in accounts.values()
            if a.code == "2100" and a.type == AccountType.liability
        ),
        None,
    )
    receipts = {r.id for r in db.query(Receipt.id).filter_by(user_id=user.id)}
    entries = {
        e.id: e
        for e in db.query(JournalEntry)
        .options(selectinload(JournalEntry.lines))
        .filter_by(user_id=user.id)
    }
    txns = db.query(Transaction).filter_by(user_id=user.id).all()
    errors = set()
    if cash is None:
        errors.add("cash_account")
    debit = credit = change = Decimal("0.00")
    linked = Counter()
    posted_receipts = set()
    lines = {}
    for entry in entries.values():
        lines[entry.id] = Counter(
            (line.account_id, line.debit, line.credit) for line in entry.lines
        )
        if (
            len(entry.lines) not in (2, 3)
            or sum(line.debit - line.credit for line in entry.lines) != 0
        ):
            errors.add("balance")
        for line in entry.lines:
            if line.account_id not in accounts:
                errors.add("account")
            debit += line.debit
            credit += line.credit
            if line.account_id == cash:
                change += line.debit - line.credit
    for txn in txns:
        linked[txn.entry_id] += 1
        entry = entries.get(txn.entry_id)
        incoming = txn.kind == TxnKind.money_in
        category = accounts.get(txn.category_account_id)
        if not category or category.type != (
            AccountType.income if incoming else AccountType.expense
        ):
            errors.add("category")
        if txn.receipt_id is not None:
            if txn.receipt_id not in receipts:
                errors.add("receipt")
            if txn.status == TxnStatus.posted:
                if txn.receipt_id in posted_receipts:
                    errors.add("duplicate_receipt")
                posted_receipts.add(txn.receipt_id)
        dr, cr = (
            (cash, txn.category_account_id)
            if incoming
            else (txn.category_account_id, cash)
        )
        expected = Counter([(dr, txn.amount, 0), (cr, 0, txn.amount - txn.sales_tax)])
        if txn.sales_tax:
            if (
                not incoming
                or not txn.is_business
                or not 0 < txn.sales_tax < txn.amount
            ):
                errors.add("sales_tax")
            expected[(liability, 0, txn.sales_tax)] += 1
        if (
            txn.amount <= 0
            or not entry
            or entry.entry_date != txn.txn_date
            or entry.source == EntrySource.reversal
            or entry.reverses_id is not None
            or lines[entry.id] != expected
        ):
            errors.add("posting")
        if txn.status == TxnStatus.voided:
            linked[txn.voided_by_entry_id] += 1
            reversal = entries.get(txn.voided_by_entry_id)
            if (
                not reversal
                or reversal.reverses_id != txn.entry_id
                or reversal.source != EntrySource.reversal
                or lines[reversal.id]
                != Counter((account, c, d) for account, d, c in expected.elements())
            ):
                errors.add("reversal")
        elif txn.voided_by_entry_id is not None:
            errors.add("status")
    if linked != Counter(entries.keys()):
        errors.add("entry_link")
    result = {"ok": not errors, "errors": sorted(errors)}
    if not errors:
        result.update(
            entries=len(entries),
            transactions=len(txns),
            reversals=len(entries) - len(txns),
            debits=str(debit),
            credits=str(credit),
            cash_change=str(change),
        )
    return result
