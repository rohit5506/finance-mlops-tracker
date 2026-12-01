import csv
import os
from pathlib import Path

import psycopg2

ROOT_DIR = Path(__file__).resolve().parents[1]
OUTPUT_PATH = Path(__file__).resolve().parent / "data" / "transactions.csv"


def load_dotenv_file(env_path: Path) -> None:
    """Populate os.environ from a .env file without overriding existing vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def export_transactions() -> int:
    """Export labeled transactions from PostgreSQL to ml_service/data/transactions.csv."""
    load_dotenv_file(ROOT_DIR / ".env")

    # Default to localhost when running export_data.py from the host machine
    host = os.getenv("EXPORT_DB_HOST", "localhost")
    port = int(os.getenv("POSTGRES_PORT", "5432"))
    dbname = os.getenv("POSTGRES_DB", "finance_db")
    user = os.getenv("POSTGRES_USER", "admin")
    password = os.getenv("POSTGRES_PASSWORD", "")

    conn = psycopg2.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT description, amount::float AS amount, category_id
                FROM transactions
                WHERE description IS NOT NULL AND category_id IS NOT NULL
                ORDER BY id ASC;
                """
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["description", "amount", "category_id"])
        writer.writerows(rows)

    print(f"Exported {len(rows)} rows to {OUTPUT_PATH}")
    return len(rows)


if __name__ == "__main__":
    export_transactions()
