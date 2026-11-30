from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
import sys
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

# Ensure backend/ is importable whether pytest runs from repo root or backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import app  # noqa: E402

client = TestClient(app)


def _mock_cursor_ctx(fetchone_value=None, fetchall_value=None):
    """Build a mock get_db_cursor context manager yielding a MagicMock cursor."""
    cur = MagicMock()
    cur.fetchone.return_value = fetchone_value
    cur.fetchall.return_value = fetchall_value if fetchall_value is not None else []

    @contextmanager
    def _ctx(commit: bool = False):
        yield cur

    return _ctx, cur


def test_health_ok():
    ctx, cur = _mock_cursor_ctx()
    with patch("main.get_db_cursor", ctx):
        resp = client.get("/health")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "connected"}
    cur.execute.assert_called_once_with("SELECT 1;")


def test_get_transactions_mocked():
    sample_rows = [
        {
            "id": 1,
            "user_id": 1,
            "category_id": 2,
            "category_name": "Groceries",
            "category_type": "expense",
            "amount": 48.50,
            "description": "Trader Joes",
            "transaction_date": date(2026, 11, 20),
            "is_ml_predicted": False,
            "created_at": datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc),
        }
    ]
    ctx, cur = _mock_cursor_ctx(fetchall_value=sample_rows)
    with patch("main.get_db_cursor", ctx):
        resp = client.get("/transactions?limit=10&category_id=2")

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["description"] == "Trader Joes"
    assert data[0]["amount"] == 48.50
    cur.execute.assert_called_once()


def test_post_transaction_success():
    created_row = {
        "id": 42,
        "user_id": 1,
        "category_id": 2,
        "amount": 19.99,
        "description": "Coffee beans",
        "transaction_date": date(2026, 11, 30),
        "is_ml_predicted": True,
        "created_at": datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc),
    }
    ctx, cur = _mock_cursor_ctx(fetchone_value=created_row)
    payload = {
        "user_id": 1,
        "category_id": 2,
        "amount": 19.99,
        "description": "Coffee beans",
        "transaction_date": "2026-11-30",
        "is_ml_predicted": True,
    }
    with patch("main.get_db_cursor", ctx):
        resp = client.post("/transactions", json=payload)

    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] == 42
    assert body["amount"] == 19.99
    assert body["is_ml_predicted"] is True
    cur.execute.assert_called_once()


def test_post_transaction_invalid_amount():
    for bad_amount in (0, -15.5):
        resp = client.post(
            "/transactions",
            json={
                "user_id": 1,
                "category_id": 2,
                "amount": bad_amount,
                "description": "Invalid purchase",
                "transaction_date": "2026-11-30",
            },
        )
        assert resp.status_code == 422
