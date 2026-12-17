from hashlib import sha256
from sqlalchemy.dialects.sqlite import insert

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Account, Submission, Transaction, User
from ..schemas import CategoryOut, TxnCorrect, TxnCreate, TxnOut
from ..services import corrections, ledger
from .deps import current_user

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return (
        db.query(Account)
        .filter(
            Account.user_id == user.id,
            Account.active.is_(True),
            Account.type.in_(["income", "expense"]),
        )
        .order_by(Account.code)
        .all()
    )


@router.get("/transactions", response_model=list[TxnOut])
def list_transactions(
    limit: int = 50, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    return (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.txn_date.desc(), Transaction.id.desc())
        .limit(limit)
        .all()
    )


@router.post("/transactions", response_model=TxnOut)
def create_transaction(
    body: TxnCreate, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    key = str(body.submission_id)
    payload = body.model_dump_json(exclude={"sales_tax"} if not body.sales_tax else set())
    fingerprint = sha256(payload.encode()).hexdigest()
    try:
        claimed = db.scalar(
            insert(Submission)
            .values(user_id=user.id, key=key, fingerprint=fingerprint)
            .on_conflict_do_nothing()
            .returning(Submission.key)
        )
        submission = db.get(Submission, (user.id, key))
        if claimed is None:
            if submission.fingerprint != fingerprint:
                raise HTTPException(409, "Submission already used")
            txn = (
                db.query(Transaction)
                .filter_by(id=submission.transaction_id, user_id=user.id)
                .one()
            )
        else:
            txn = ledger.record_transaction(
                db, user, commit=False, **body.model_dump(exclude={"submission_id"})
            )
            submission.transaction_id = txn.id
        db.commit()
        return txn
    except ValueError as exc:
        db.rollback()
        raise HTTPException(400, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.post("/transactions/{txn_id}/void", response_model=TxnOut)
def void_transaction(
    txn_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    try:
        return ledger.void_transaction(db, user, txn_id)
    except ValueError:
        raise HTTPException(404)
    except ledger.AlreadyVoided:
        raise HTTPException(status_code=409, detail="transaction already undone")


@router.post("/transactions/{txn_id}/correct", response_model=TxnOut)
def correct_transaction(
    txn_id: int,
    body: TxnCorrect,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """The user's "edit": reverse the original and post the fixed values."""
    try:
        return corrections.correct_transaction(
            db,
            user,
            txn_id,
            txn_date=body.txn_date,
            amount=body.amount,
            sales_tax=body.sales_tax,
            category_account_id=body.category_account_id,
            counterparty=body.counterparty,
            is_business=body.is_business,
            method=body.method,
        )
    except corrections.CorrectionNotFound:
        raise HTTPException(status_code=404, detail="transaction not found")
    except ledger.AlreadyVoided:
        raise HTTPException(status_code=409, detail="transaction already undone")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
