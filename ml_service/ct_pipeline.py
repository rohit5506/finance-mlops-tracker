import argparse
import csv
import os
from pathlib import Path

import httpx
import mlflow
import mlflow.sklearn
from mlflow.exceptions import MlflowException
from mlflow.tracking import MlflowClient
import pandas as pd
from prefect import flow, get_run_logger, task
import psycopg2
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

try:
    from evidently import Report
    from evidently.presets import DataDriftPreset
except ImportError:
    from evidently.report import Report
    from evidently.metric_preset import DataDriftPreset

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(__file__).resolve().parent / "data"
REFERENCE_PATH = DATA_DIR / "transactions.csv"
LATEST_PATH = DATA_DIR / "latest_transactions.csv"
REPORT_PATH = Path(__file__).resolve().parent / "reports" / "drift_report.html"
MODEL_NAME = "expense-categorizer"


def _load_dotenv_file(env_path: Path) -> None:
    """Populate os.environ from .env without overriding existing variables."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def _extract_drift_detected(report_dict: dict) -> bool:
    """Extract dataset_drift boolean from Evidently 0.6.x or 0.7+ report dict."""
    for metric in report_dict.get("metrics", []):
        result = metric.get("result")
        if isinstance(result, dict) and "dataset_drift" in result:
            return bool(result["dataset_drift"])
        value = metric.get("value")
        if isinstance(value, dict) and "share" in value and "count" in value:
            # Evidently 0.7+ DriftedColumnsCount metric
            return float(value.get("share", 0.0)) > 0.5
    return False


@task(retries=2, retry_delay_seconds=5)
def export_fresh_data() -> str:
    """Export human-verified transactions (is_ml_predicted = FALSE) from PostgreSQL."""
    logger = get_run_logger()
    _load_dotenv_file(ROOT_DIR / ".env")

    conn = psycopg2.connect(
        host=os.getenv("EXPORT_DB_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "finance_db"),
        user=os.getenv("POSTGRES_USER", "admin"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT description, amount::float AS amount, category_id
                FROM transactions
                WHERE is_ml_predicted = FALSE
                  AND description IS NOT NULL
                  AND category_id IS NOT NULL
                ORDER BY id ASC;
                """
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with LATEST_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["description", "amount", "category_id"])
        writer.writerows(rows)

    logger.info("Exported %d human-verified rows to %s", len(rows), LATEST_PATH)
    return str(LATEST_PATH)


@task
def check_data_drift(fresh_csv_path: str) -> bool:
    """Compare reference CSV against fresh export with Evidently AI and save HTML report."""
    logger = get_run_logger()
    if not REFERENCE_PATH.exists():
        raise FileNotFoundError(f"Reference dataset not found at {REFERENCE_PATH}")

    reference_df = pd.read_csv(REFERENCE_PATH)
    current_df = pd.read_csv(fresh_csv_path)

    target_cols = [c for c in ["amount", "category_id"] if c in reference_df.columns and c in current_df.columns]
    reference_slice = reference_df[target_cols].dropna().copy()
    current_slice = current_df[target_cols].dropna().copy()

    report = Report(metrics=[DataDriftPreset()])
    result = report.run(current_data=current_slice, reference_data=reference_slice)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if result is not None and hasattr(result, "save_html"):
        result.save_html(str(REPORT_PATH))
        report_dict = result.dict() if hasattr(result, "dict") else {}
    else:
        report.save_html(str(REPORT_PATH))
        report_dict = report.as_dict() if hasattr(report, "as_dict") else {}

    drift_detected = _extract_drift_detected(report_dict)
    logger.info("Drift check complete: drift_detected=%s (report=%s)", drift_detected, REPORT_PATH)
    return drift_detected


@task(retries=2, retry_delay_seconds=5)
def train_challenger(fresh_csv_path: str) -> dict:
    """Train a challenger scikit-learn pipeline and register it in MLflow."""
    logger = get_run_logger()
    df = pd.read_csv(fresh_csv_path).dropna(subset=["description", "category_id"])
    X = df["description"].astype(str)
    y = df["category_id"].astype(int)

    stratify_target = y if y.value_counts().min() >= 2 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=stratify_target
    )

    pipeline = Pipeline(
        steps=[
            ("tfidf", TfidfVectorizer(max_features=5000, ngram_range=(1, 2))),
            ("clf", LogisticRegression(max_iter=1000, random_state=42)),
        ]
    )

    tracking_uri = os.getenv("FINANCE_MLFLOW_URI", "http://localhost:5001")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(MODEL_NAME)

    with mlflow.start_run(run_name="ct-challenger"):
        pipeline.fit(X_train, y_train)
        preds = pipeline.predict(X_test)
        acc = float(accuracy_score(y_test, preds))
        f1 = float(f1_score(y_test, preds, average="weighted"))

        mlflow.log_params({"max_features": 5000, "ngram_range": "(1, 2)", "max_iter": 1000})
        mlflow.log_metrics({"accuracy": acc, "f1_weighted": f1})

        model_info = mlflow.sklearn.log_model(
            sk_model=pipeline,
            artifact_path="model",
            registered_model_name=MODEL_NAME,
        )

    version = str(model_info.registered_model_version)
    logger.info("Trained challenger v%s (accuracy=%.4f, f1_weighted=%.4f)", version, acc, f1)
    return {"version": version, "f1_weighted": f1}


@task(retries=2, retry_delay_seconds=5)
def evaluate_and_promote(challenger: dict) -> bool:
    """Promote challenger to @champion if it beats current champion, then reload ml_service."""
    logger = get_run_logger()
    tracking_uri = os.getenv("FINANCE_MLFLOW_URI", "http://localhost:5001")
    ml_service_url = os.getenv("ML_SERVICE_URL", "http://localhost:8001").rstrip("/")
    client = MlflowClient(tracking_uri=tracking_uri)

    new_version = challenger["version"]
    new_f1 = float(challenger["f1_weighted"])

    champion_f1 = None
    try:
        champion_mv = client.get_model_version_by_alias(MODEL_NAME, "champion")
        champion_run = client.get_run(champion_mv.run_id)
        champion_f1 = float(champion_run.data.metrics.get("f1_weighted", 0.0))
    except MlflowException:
        logger.info("No existing @champion model found; challenger will be promoted.")

    if champion_f1 is None or new_f1 > champion_f1:
        client.set_registered_model_alias(MODEL_NAME, "champion", new_version)
        logger.info(
            "Promoted v%s to @champion (new f1=%.4f vs previous=%s)",
            new_version,
            new_f1,
            f"{champion_f1:.4f}" if champion_f1 is not None else "None",
        )
        resp = httpx.post(f"{ml_service_url}/reload", timeout=15.0)
        resp.raise_for_status()
        logger.info("Reloaded ml_service: %s", resp.json())
        return True

    logger.info(
        "Kept existing @champion (f1=%.4f >= challenger v%s f1=%.4f)",
        champion_f1,
        new_version,
        new_f1,
    )
    return False


@flow(name="expense-categorizer-ct")
def expense_categorizer_ct(force_retrain: bool = False) -> None:
    """Prefect Continuous Training flow: export -> drift check -> conditional train -> promote."""
    fresh_csv = export_fresh_data()
    drift_detected = check_data_drift(fresh_csv)
    if drift_detected or force_retrain:
        challenger = train_challenger(fresh_csv)
        evaluate_and_promote(challenger)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run expense-categorizer Prefect CT flow.")
    parser.add_argument("--force-retrain", action="store_true", help="Force challenger training even without drift.")
    args = parser.parse_args()
    expense_categorizer_ct(force_retrain=args.force_retrain)
