from typing import Literal
from uuid import UUID
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from .models import TxnKind


class CategoryOut(BaseModel):
    id: int
    code: str
    name_en: str
    name_es: str
    type: str
    is_business: bool
    schedule_c_line: str | None

    class Config:
        from_attributes = True


class TxnCreate(BaseModel):
    submission_id: UUID
    kind: TxnKind
    txn_date: date
    sales_tax: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    category_account_id: int
    counterparty: str = ""
    is_business: bool = False
    method: str = "cash"
    memo: str = ""


class TxnCorrect(BaseModel):
    """Corrected values for a saved entry. The direction (in/out) can't change;
    method defaults to the original's."""
    txn_date: date
    sales_tax: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    category_account_id: int
    counterparty: str = ""
    is_business: bool = False
    method: str | None = None


class TxnOut(BaseModel):
    id: int
    kind: TxnKind
    txn_date: date
    amount: Decimal
    sales_tax: Decimal
    counterparty: str
    category_account_id: int
    is_business: bool
    method: str
    status: str
    receipt_id: int | None

    class Config:
        from_attributes = True


class TextCapture(BaseModel):
    text: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    locale: Literal["en", "es"] | None = None
    source: Literal["text", "voice"] = "text"


class ExtractionOut(BaseModel):
    receipt_id: int | None = None
    merchant: str
    amount: float
    date: str | None
    category_code: str
    is_business: bool
    confidence: float
    note: str
    kind: TxnKind | None = None
    transcript: str = ""
    auto_posted: bool
    transaction_id: int | None = None


class ReviewDraft(BaseModel):
    """What the AI thinks the receipt says — editable, never auto-posted."""
    kind: TxnKind | None = None
    transcript: str = ""
    merchant: str = ""
    amount: float = 0.0
    date: str | None = None
    category_code: str = ""
    is_business: bool = False
    note: str = ""


class ReviewItemOut(BaseModel):
    receipt_id: int
    source: str
    created_at: datetime
    confidence: float
    has_image: bool
    draft: ReviewDraft


class ReviewConfirm(BaseModel):
    kind: TxnKind
    correct_direction: bool = Field(default=False, strict=True)
    sales_tax: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    txn_date: date
    category_account_id: int
    counterparty: str = ""
    is_business: bool = False
    method: str = "cash"


class TaxCardOut(BaseModel):
    """Next estimated-tax payment: due date, the months it covers, and the
    set-aside added up for those months so far."""
    due_date: date
    period_start: date
    period_end: date
    set_aside: float | None


class DashboardOut(BaseModel):
    year: int
    month: int
    money_in: float
    money_out: float
    net: float
    sales_tax_collected: float
    business_profit: float
    tax_set_aside: float | None
