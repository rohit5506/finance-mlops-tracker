import os
from pathlib import Path

import pandas as pd
import psycopg2

try:
    from evidently import Report
    from evidently.presets import DataDriftPreset
except ImportError:
    from evidently.report import Report
    from evidently.metric_preset import DataDriftPreset

ROOT_DIR = Path(__file__).resolve().parents[1]
REFERENCE_PATH = Path(__file__).resolve().parent / "data" / "transactions.csv"
REPORT_PATH = Path(__file__).resolve().parent / "reports" / "drift_report.html"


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


def fetch_current_transactions(limit: int = 500) -> pd.DataFrame:
    """Fetch the latest transactions from PostgreSQL as the current dataset."""
    load_dotenv_file(ROOT_DIR / ".env")
    conn = psycopg2.connect(
        host=os.getenv("EXPORT_DB_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "finance_db"),
        user=os.getenv("POSTGRES_USER", "admin"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
    )
    try:
        query = """
            SELECT amount::float AS amount, category_id
            FROM transactions
            WHERE amount IS NOT NULL AND category_id IS NOT NULL
            ORDER BY transaction_date DESC, id DESC
            LIMIT %s;
        """
        with conn.cursor() as cur:
            cur.execute(query, (limit,))
            rows = cur.fetchall()
        return pd.DataFrame(rows, columns=["amount", "category_id"])
    finally:
        conn.close()


def generate_drift_report() -> Path:
    """Compare reference CSV and latest 500 PostgreSQL rows using Evidently."""
    if not REFERENCE_PATH.exists():
        raise FileNotFoundError(
            f"Reference dataset not found at {REFERENCE_PATH}. Run ml_service/export_data.py first."
        )

    reference_df = pd.read_csv(REFERENCE_PATH)
    current_df = fetch_current_transactions(limit=500)

    target_cols = [col for col in ["amount", "category_id"] if col in reference_df.columns]
    if not target_cols:
        raise ValueError("Reference dataset must contain at least 'amount' or 'category_id'.")

    reference_slice = reference_df[target_cols].dropna().copy()
    current_slice = current_df[target_cols].dropna().copy()

    report = Report(metrics=[DataDriftPreset()])
    result = report.run(current_data=current_slice, reference_data=reference_slice)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if result is not None and hasattr(result, "save_html"):
        result.save_html(str(REPORT_PATH))
    else:
        report.save_html(str(REPORT_PATH))

    print(f"Saved Evidently Data Drift report to {REPORT_PATH}")
    return REPORT_PATH


if __name__ == "__main__":
    generate_drift_report()
