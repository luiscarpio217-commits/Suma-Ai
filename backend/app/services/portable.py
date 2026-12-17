"""Account portability. Never include auth material or local file paths."""

from pathlib import Path
import json
from tempfile import SpooledTemporaryFile
from zipfile import ZipFile, ZIP_DEFLATED

from ..config import settings
from ..models import (
    ExtractionUsage,
    Account,
    Identity,
    JournalEntry,
    JournalLine,
    Receipt,
    Transaction,
)


def image_path(receipt):
    path = Path(receipt.file_path)
    root = Path(settings.upload_dir).resolve()
    if (
        not path.is_file()
        or path.is_symlink()
        or path.resolve().parent != root
        or path.suffix.lower() not in {".png", ".jpg", ".jpeg"}
    ):
        raise FileNotFoundError()
    return path


def row(obj):
    return {
        column.name: getattr(obj, column.name)
        for column in obj.__table__.columns
        if column.name != "file_path"
    }


def account_copy(db, user):
    identity = db.query(Identity).filter_by(user_id=user.id).one_or_none()
    data = {
        "profile": row(user),
        "email": identity.email if identity else None,
        "receipts": [],
    }
    data["extraction_usage"] = [
        row(r) for r in db.query(ExtractionUsage).filter_by(user_id=user.id)
    ]
    for model in (Transaction, Account, JournalEntry):
        records = db.query(model).filter_by(user_id=user.id).order_by(model.id)
        data[model.__tablename__] = [row(r) for r in records]
    lines = (
        db.query(JournalLine).join(JournalEntry).filter(JournalEntry.user_id == user.id)
    )
    data["journal_lines"] = [row(line) for line in lines.order_by(JournalLine.id)]
    output = SpooledTemporaryFile(max_size=2 * 1024 * 1024)
    try:
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for receipt in (
                db.query(Receipt).filter_by(user_id=user.id).order_by(Receipt.id)
            ):
                item = row(receipt)
                if receipt.file_path:
                    path = image_path(receipt)
                    item["image"] = f"receipts/{receipt.id}{path.suffix}"
                    archive.write(path, item["image"])
                data["receipts"].append(item)
            archive.writestr(
                "account.json",
                json.dumps(
                    data,
                    ensure_ascii=False,
                    default=lambda v: getattr(v, "value", str(v)),
                ),
            )
        output.seek(0)
        return output
    except Exception:
        output.close()
        raise
