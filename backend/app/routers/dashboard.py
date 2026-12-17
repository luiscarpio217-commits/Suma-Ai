from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..schemas import DashboardOut, TaxCardOut
from ..services import history as history_svc
from ..services import ledger
from ..services import tax_card as tax_card_svc
from .deps import current_user, verified_user

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(year: int | None = None, month: int | None = None,
              db: Session = Depends(get_db), user: User = Depends(verified_user)):
    today = date.today()
    return ledger.month_summary(db, user, year or today.year, month or today.month)


@router.get("/history", response_model=list[DashboardOut])
def history(months: int = Query(12, ge=1, le=36), db: Session = Depends(get_db),
            user: User = Depends(verified_user)):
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
