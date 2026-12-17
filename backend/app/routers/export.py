from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..services import export as export_svc, portable
from .deps import verified_user

router = APIRouter(prefix="/api/export")
Year = Annotated[int | None, Query(ge=1, le=9998)]


def download(name, content):
    return Response(
        content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
    )


@router.get("/schedule-c.csv")
def schedule_c(
    year: Year = None,
    db: Session = Depends(get_db),
    user: User = Depends(verified_user),
):
    year = year or date.today().year
    return download(
        f"schedule-c-{year}", export_svc.schedule_c_summary_csv(db, user, year)
    )


@router.get("/transactions.csv")
def transactions(
    year: Year = None,
    db: Session = Depends(get_db),
    user: User = Depends(verified_user),
):
    year = year or date.today().year
    return download(f"transactions-{year}", export_svc.transactions_csv(db, user, year))


@router.get("/account.zip")
def account(db: Session = Depends(get_db), user: User = Depends(verified_user)):
    try:
        archive = portable.account_copy(db, user)
    except OSError:
        raise HTTPException(409, "Could not prepare a complete copy") from None

    def chunks():
        with archive:
            while block := archive.read(65536):
                yield block

    return StreamingResponse(
        chunks(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="suma.zip"'},
    )
