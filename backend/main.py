from contextlib import contextmanager
from datetime import date
import os
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
import httpx
from prometheus_fastapi_instrumentator import Instrumentator
import psycopg2
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

app = FastAPI(title="Finance MLOps Tracker API", version="0.1.0")
Instrumentator().instrument(app).expose(app)
ML_SERVICE_URL = os.getenv("ML_SERVICE_URL", "http://ml_service:8001").rstrip("/")


def get_db_params() -> dict:
    """Read PostgreSQL connection settings from environment variables."""
    return {
        "host": os.getenv("POSTGRES_HOST", "postgres"),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.getenv("POSTGRES_DB", "finance_db"),
        "user": os.getenv("POSTGRES_USER", "admin"),
        "password": os.getenv("POSTGRES_PASSWORD", ""),
    }


@contextmanager
def get_db_cursor(commit: bool = False):
    """Provide a PostgreSQL RealDictCursor and manage connection lifecycle."""
    conn = psycopg2.connect(**get_db_params(), cursor_factory=RealDictCursor)
    try:
        with conn.cursor() as cur:
            yield cur
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


class TransactionCreate(BaseModel):
    user_id: int = Field(default=1, ge=1)
    category_id: Optional[int] = Field(default=None, ge=1)
    amount: float = Field(..., gt=0)
    description: str = Field(..., min_length=1, max_length=255)
    transaction_date: date
    is_ml_predicted: bool = False


def predict_category_from_ml(description: str) -> int:
    """Call ml_service /predict to infer category_id from transaction description."""
    try:
        resp = httpx.post(
            f"{ML_SERVICE_URL}/predict",
            json={"description": description},
            timeout=5.0,
        )
        resp.raise_for_status()
        return int(resp.json()["category_id"])
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"ML categorization service unavailable: {exc}",
        )


@app.get("/health")
def health_check():
    """Verify API and PostgreSQL database connectivity."""
    try:
        with get_db_cursor() as cur:
            cur.execute("SELECT 1;")
        return {"status": "ok", "database": "connected"}
    except psycopg2.Error as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")


@app.get("/categories")
def list_categories():
    """Return all transaction categories."""
    with get_db_cursor() as cur:
        cur.execute(
            "SELECT id, name, type, description FROM categories ORDER BY id ASC;"
        )
        return cur.fetchall()


@app.get("/transactions")
def list_transactions(
    limit: int = Query(default=50, ge=1, le=500),
    category_id: Optional[int] = Query(default=None, ge=1),
):
    """Return recent transactions with optional category filter and row limit."""
    query = """
        SELECT
            t.id,
            t.user_id,
            t.category_id,
            c.name AS category_name,
            c.type AS category_type,
            t.amount::float AS amount,
            t.description,
            t.transaction_date,
            t.is_ml_predicted,
            t.created_at
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
    """
    params: list = []
    if category_id is not None:
        query += " WHERE t.category_id = %s"
        params.append(category_id)

    query += " ORDER BY t.transaction_date DESC, t.id DESC LIMIT %s;"
    params.append(limit)

    with get_db_cursor() as cur:
        cur.execute(query, tuple(params))
        return cur.fetchall()


@app.post("/transactions", status_code=201)
def create_transaction(payload: TransactionCreate):
    """Insert a new transaction, auto-predicting category_id via ML if omitted."""
    description = payload.description.strip()
    category_id = payload.category_id
    is_ml_predicted = payload.is_ml_predicted

    if category_id is None:
        category_id = predict_category_from_ml(description)
        is_ml_predicted = True

    query = """
        INSERT INTO transactions (
            user_id, category_id, amount, description, transaction_date, is_ml_predicted
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING
            id,
            user_id,
            category_id,
            amount::float AS amount,
            description,
            transaction_date,
            is_ml_predicted,
            created_at;
    """
    try:
        with get_db_cursor(commit=True) as cur:
            cur.execute(
                query,
                (
                    payload.user_id,
                    category_id,
                    payload.amount,
                    description,
                    payload.transaction_date,
                    is_ml_predicted,
                ),
            )
            return cur.fetchone()
    except psycopg2.IntegrityError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid transaction data: {exc.pgerror}")


@app.get("/analytics/summary")
def analytics_summary():
    """Return total amount and transaction count per category using LEFT JOIN."""
    query = """
        SELECT
            c.id AS category_id,
            c.name AS category_name,
            c.type AS category_type,
            COALESCE(SUM(t.amount), 0)::float AS total_amount,
            COUNT(t.id)::int AS transaction_count
        FROM categories c
        LEFT JOIN transactions t ON c.id = t.category_id
        GROUP BY c.id, c.name, c.type
        ORDER BY total_amount DESC, c.id ASC;
    """
    with get_db_cursor() as cur:
        cur.execute(query)
        return cur.fetchall()
