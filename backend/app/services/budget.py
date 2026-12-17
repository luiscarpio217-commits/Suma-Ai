"""Reserve provider attempts before network access, even when a request fails."""

from datetime import datetime, timezone
from sqlalchemy.dialects.sqlite import insert

from ..config import settings
from ..models import ExtractionUsage


def configured():
    return bool(settings.anthropic_api_key)


def reserve(db, user_id, day=None):
    limit = settings.extraction_daily_limit
    if limit <= 0 or not configured():
        return False
    day = day or datetime.now(timezone.utc).date()
    stmt = insert(ExtractionUsage).values(user_id=user_id, day=day, attempts=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=["user_id", "day"],
        set_={"attempts": ExtractionUsage.attempts + 1},
        where=ExtractionUsage.attempts < limit,
    ).returning(ExtractionUsage.attempts)
    allowed = db.scalar(stmt) is not None
    db.commit()
    return allowed
