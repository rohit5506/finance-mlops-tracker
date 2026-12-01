import os
from pathlib import Path

import mlflow
import mlflow.sklearn
from mlflow.tracking import MlflowClient
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

DATA_PATH = Path(__file__).resolve().parent / "data" / "transactions.csv"
MODEL_NAME = "expense-categorizer"


def train() -> None:
    """Train TF-IDF + LogisticRegression pipeline and register champion model in MLflow."""
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Training data not found at {DATA_PATH}. Run ml_service/export_data.py first."
        )

    df = pd.read_csv(DATA_PATH).dropna(subset=["description", "category_id"])
    X = df["description"].astype(str)
    y = df["category_id"].astype(int)

    test_size = 0.2
    random_state = 42
    max_features = 5000
    ngram_range = (1, 2)
    max_iter = 1000

    stratify_target = y if y.value_counts().min() >= 2 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=stratify_target
    )

    pipeline = Pipeline(
        steps=[
            ("tfidf", TfidfVectorizer(max_features=max_features, ngram_range=ngram_range)),
            ("clf", LogisticRegression(max_iter=max_iter, random_state=random_state)),
        ]
    )

    tracking_uri = os.getenv("FINANCE_MLFLOW_URI", "http://localhost:5001")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(MODEL_NAME)

    with mlflow.start_run(run_name="tfidf-logreg"):
        pipeline.fit(X_train, y_train)
        preds = pipeline.predict(X_test)

        acc = float(accuracy_score(y_test, preds))
        f1 = float(f1_score(y_test, preds, average="weighted"))

        mlflow.log_params(
            {
                "max_features": max_features,
                "ngram_range": str(ngram_range),
                "max_iter": max_iter,
                "test_size": test_size,
                "train_rows": len(X_train),
                "test_rows": len(X_test),
            }
        )
        mlflow.log_metrics({"accuracy": acc, "f1_weighted": f1})

        model_info = mlflow.sklearn.log_model(
            sk_model=pipeline,
            artifact_path="model",
            registered_model_name=MODEL_NAME,
        )

        client = MlflowClient(tracking_uri=tracking_uri)
        client.set_registered_model_alias(
            name=MODEL_NAME,
            alias="champion",
            version=model_info.registered_model_version,
        )

        print(
            f"Registered {MODEL_NAME} v{model_info.registered_model_version} "
            f"with @champion alias (accuracy={acc:.4f}, f1_weighted={f1:.4f})"
        )


if __name__ == "__main__":
    train()
