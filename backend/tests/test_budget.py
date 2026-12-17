from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest.mock import Mock

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.seed import seed
from app.models import User
from app.services import budget, categorize
from app.config import settings


def test_shared_allowance_and_fallback(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    monkeypatch.setattr(settings, "extraction_daily_limit", 1)
    monkeypatch.setattr(budget, "configured", lambda: True)
    provider = Mock(return_value={})
    monkeypatch.setattr(categorize, "extract_from_receipt", provider)
    monkeypatch.setattr(categorize, "extract_from_text", provider)
    assert (
        client.post(
            "/api/capture/photo", files={"file": ("a.jpg", b"invalid")}
        ).status_code
        == 415
    )
    assert (
        client.post(
            "/api/capture/photo", files={"file": ("a.jpg", b"\xff\xd8\xff")}
        ).status_code
        == 200
    )
    for source in ["text", "voice"]:
        assert (
            client.post(
                "/api/capture/text", json={"source": source, "text": "test"}
            ).status_code
            == 200
        )
    assert provider.call_count == 1
    assert len(client.get("/api/review").json()) == 3
    assert client.get("/api/transactions").json() == []


def test_concurrent_limit_day_and_user(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'usage.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "extraction_daily_limit", 2)
    monkeypatch.setattr(budget, "configured", lambda: True)
    with Session(engine) as db:
        a = seed(db)
        b = User(name="B")
        db.add(b)
        db.commit()
        aid, bid = a.id, b.id

    def attempt(_):
        with Session(engine) as session:
            return budget.reserve(session, aid, date(2026, 2, 2))

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(attempt, range(12))) == 2
    with Session(engine) as db:
        assert budget.reserve(db, bid, date(2026, 2, 2))
        assert budget.reserve(db, aid, date(2026, 2, 3))
        monkeypatch.setattr(settings, "extraction_daily_limit", 0)
        assert not budget.reserve(db, aid, date(2026, 2, 4))
