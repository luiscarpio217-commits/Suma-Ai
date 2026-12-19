import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Account, Receipt, ReceiptStatus, User
from ..schemas import ExtractionOut, ReviewDraft, TextCapture
from ..services import categorize, budget
from .deps import current_user

router = APIRouter(prefix="/api/capture", dependencies=[Depends(current_user)])

MAX_PHOTO_BYTES = 10 * 1024 * 1024

# Phone cameras give JPEG and screenshots PNG; the PWA converts anything else
# the phone can open (WebP, iPhone HEIC) to JPEG before uploading. The saved
# extension comes from these bytes, never from the uploaded file's name —
# categorize.py derives the media type it sends from that extension.
PHOTO_SIGNATURES = ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"))


def _photo_extension(data: bytes) -> str | None:
    return next(
        (ext for magic, ext in PHOTO_SIGNATURES if data.startswith(magic)), None
    )


def _queue(db, receipt, extraction):
    # Treat every field returned by the provider as untrusted input.
    try:
        draft = ReviewDraft.model_validate(extraction, strict=False)
        confidence = float(extraction.get("confidence", 0))
        if not 0 <= confidence <= 1 or not 0 <= draft.amount < 10**10:
            raise ValueError()
    except (TypeError, ValueError, OverflowError):
        draft, confidence = ReviewDraft(), 0
    draft.transcript = receipt.raw_text or ""
    if confidence < settings.confidence_gate:
        draft.category_code = ""
    receipt.extracted_json = draft.model_dump_json(exclude={"transcript"})
    receipt.status = ReceiptStatus.needs_review
    receipt.confidence = confidence
    db.add(receipt)
    db.flush()
    result = ExtractionOut(
        receipt_id=receipt.id,
        confidence=confidence,
        auto_posted=False,
        **draft.model_dump(),
    )
    db.commit()
    return result


@router.post("/photo", response_model=ExtractionOut)
def capture_photo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    data = file.file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="photo too large")
    ext = _photo_extension(data)
    if ext is None:
        raise HTTPException(status_code=415, detail="not a JPEG or PNG photo")
    dest = Path(settings.upload_dir) / f"{uuid.uuid4().hex}{ext}"
    try:
        dest.write_bytes(data)
        receipt = Receipt(user_id=user.id, file_path=str(dest), source="photo")
        accounts = db.query(Account).filter_by(user_id=user.id).all()
        extraction = (
            categorize.extract_from_receipt(str(dest), accounts, user.locale)
            if budget.reserve(db, user.id)
            else {}
        )
        return _queue(db, receipt, extraction)
    except Exception:
        db.rollback()
        dest.unlink(missing_ok=True)
        raise


@router.post("/text", response_model=ExtractionOut)
def capture_text(
    body: TextCapture, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    receipt = Receipt(
        user_id=user.id, file_path="", source=body.source, raw_text=body.text
    )
    accounts = db.query(Account).filter_by(user_id=user.id).all()
    extraction = (
        categorize.extract_from_text(body.text, accounts, body.locale or user.locale)
        if budget.reserve(db, user.id)
        else {}
    )
    return _queue(db, receipt, extraction)
