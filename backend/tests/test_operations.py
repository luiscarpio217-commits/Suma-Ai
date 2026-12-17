import logging
from unittest.mock import patch

import pytest

from app.config import settings
from app.main import production_checks


def test_production_settings(monkeypatch):
    monkeypatch.setattr(settings, "production", True)
    monkeypatch.setattr(settings, "public_url", "http://example.org")
    with pytest.raises(RuntimeError):
        production_checks()


def test_health_and_redaction(client, caplog):
    assert client.get("/api/health").json() == {"ok": True}
    with patch(
        "app.main.check_database", side_effect=RuntimeError("sensitive-test-marker")
    ):
        with caplog.at_level(logging.ERROR):
            res = client.get("/api/health?private=sensitive-test-marker")
    assert res.status_code == 503
    assert "sensitive-test-marker" not in caplog.text + res.text
    assert "database_unavailable" in caplog.text


def test_api_exception_does_not_expose_input(client, caplog):
    with patch(
        "app.routers.transactions.ledger.void_transaction",
        side_effect=RuntimeError("private-marker"),
    ):
        res = client.post("/api/transactions/123/void?token=private-marker")
    assert res.status_code == 500
    assert "private-marker" not in caplog.text + res.text
    assert "api_failure" in caplog.text
