"""Upgrade a populated pre-Alembic database without losing a single row."""

from datetime import date
from decimal import Decimal

from alembic import command
from alembic.config import Config
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Account, Receipt, TxnKind
from app.seed import seed
from app.services import ledger


@pytest.fixture
def target(tmp_path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    cfg = Config("alembic.ini")
    cfg.attributes["engine"] = engine
    return engine, cfg


def legacy(engine):
    from alembic.script import ScriptDirectory
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    script = ScriptDirectory.from_config(Config("alembic.ini"))
    with engine.begin() as connection:
        script.get_revision("0001").module._create(
            Operations(MigrationContext.configure(connection))
        )


def snapshot(engine):
    with engine.connect() as conn:
        return {
            t.name: conn.execute(sa.select(t).order_by(t.c.id)).all()
            for t in Base.metadata.sorted_tables
            if t.name
            in {
                "users",
                "accounts",
                "receipts",
                "journal_lines",
                "journal_entries",
                "transactions",
            }
        }


def test_fresh_and_repeat(target):
    engine, cfg = target
    command.upgrade(cfg, "head")
    command.check(cfg)
    command.upgrade(cfg, "head")
    assert set(sa.inspect(engine).get_table_names()) == {
        *Base.metadata.tables,
        "alembic_version",
    }
    with pytest.raises(RuntimeError, match="restore"):
        command.downgrade(cfg, "base")


def test_preserve_populated_database(target):
    engine, cfg = target
    legacy(engine)
    with Session(engine) as db:
        user = seed(db)
        receipt = Receipt(user_id=user.id, file_path="synthetic.jpg")
        db.add(receipt)
        db.flush()
        for kind, code in [(TxnKind.money_in, "4000"), (TxnKind.money_out, "5009")]:
            category = db.query(Account).filter_by(code=code).one()
            txn = ledger.record_transaction(
                db,
                user,
                kind=kind,
                txn_date=date(2026, 2, 3),
                amount=Decimal("19.87"),
                category_account_id=category.id,
                receipt=receipt if kind == TxnKind.money_out else None,
            )
        ledger.void_transaction(db, user, txn.id)
        totals = ledger.month_summary(db, user, 2026, 2)
    before = snapshot(engine)
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")
    assert snapshot(engine) == before
    with Session(engine) as db:
        assert ledger.month_summary(db, seed(db), 2026, 2) == totals


@pytest.mark.parametrize(
    "ddl",
    [
        "CREATE TABLE users(id INTEGER PRIMARY KEY)",
        "ALTER TABLE transactions ADD COLUMN unexpected TEXT",
        "DROP INDEX ix_transactions_user_id",
    ],
)
def test_refuse_schema_drift(target, ddl):
    engine, cfg = target
    if not ddl.startswith("CREATE"):
        legacy(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql(ddl)
    with pytest.raises(RuntimeError, match="schema"):
        command.upgrade(cfg, "head")
    assert "alembic_version" not in sa.inspect(engine).get_table_names()


def test_startup_requires_migration(target):
    from app.database import require_current_schema

    engine, cfg = target
    with pytest.raises(RuntimeError, match="migration required"):
        require_current_schema(engine)
    command.upgrade(cfg, "head")
    require_current_schema(engine)


def test_reject_orphan_without_stamping(target):
    engine, cfg = target
    legacy(engine)
    with engine.begin() as conn:
        conn.execute(sa.insert(Receipt).values(user_id=987, file_path="missing.jpg"))
    before = snapshot(engine)
    with pytest.raises(RuntimeError, match="orphaned"):
        command.upgrade(cfg, "head")
    assert snapshot(engine) == before
    assert "alembic_version" not in sa.inspect(engine).get_table_names()
