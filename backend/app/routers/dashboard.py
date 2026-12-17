from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User, Transaction, TxnKind
from ..schemas import DashboardOut, TaxCardOut
from ..services import history as history_svc
from ..services import ledger
from ..services import tax_card as tax_card_svc
from .deps import current_user, verified_user

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    year: int | None = Query(None, ge=1, le=9998),
    month: int | None = Query(None, ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(verified_user),
):
    today = date.today()
    return ledger.month_summary(db, user, year or today.year, month or today.month)


@router.get("/history", response_model=list[DashboardOut])
def history(
    months: int = Query(12, ge=1, le=36),
    db: Session = Depends(get_db),
    user: User = Depends(verified_user),
):
    """The four numbers for each month before this one, newest first."""
    return history_svc.prior_months(db, user, date.today(), limit=months)


@router.get("/tax-card", response_model=TaxCardOut | None)
def tax_card(db: Session = Depends(get_db), user: User = Depends(verified_user)):
    """Next estimated-tax payment and the set-aside for the months it covers."""
    return tax_card_svc.tax_card(db, user, date.today())


@router.get("/ledger/verify")
def verify_ledger(db: Session = Depends(get_db), user: User = Depends(current_user)):
    from ..services.verify import verify

    return verify(db, user)


@router.get("/dashboard/details")
def details(
    year: int = Query(ge=1, le=9998),
    month: int = Query(ge=1, le=12),
    db: Session = Depends(get_db),
    user: User = Depends(verified_user),
):
    postings = ledger.monthly_postings(db, user, year, month)
    return [
        {
            "id": t.id,
            "txn_date": t.txn_date,
            "kind": t.kind,
            "counterparty": t.counterparty,
            "category_account_id": t.category_account_id,
            "contribution": str(
                t.amount - t.sales_tax if t.kind == TxnKind.money_in else -t.amount
            ),
        }
        for t in postings.order_by(Transaction.txn_date.desc(), Transaction.id.desc())
    ]
