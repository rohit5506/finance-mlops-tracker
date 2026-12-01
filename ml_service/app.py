from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI, HTTPException
import mlflow
import mlflow.sklearn
from prometheus_client import Counter, Histogram
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

logger = logging.getLogger("ml_service")
logging.basicConfig(level=logging.INFO)

MODEL_URI = os.getenv("MLFLOW_MODEL_URI", "models:/expense-categorizer@champion")
MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000")

_model = None


def load_champion_model():
    """Attempt to load the champion model from MLflow Model Registry."""
    global _model
    try:
        mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
        _model = mlflow.sklearn.load_model(MODEL_URI)
        logger.info("Loaded model from %s", MODEL_URI)
    except Exception as exc:
        _model = None
        logger.warning("Could not load model %s: %s", MODEL_URI, exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_champion_model()
    yield


app = FastAPI(title="Finance ML Categorizer Service", version="0.1.0", lifespan=lifespan)
Instrumentator().instrument(app).expose(app)

ML_PREDICTIONS_TOTAL = Counter(
    "ml_predictions_total",
    "Total number of ML category predictions",
    ["category_id"],
)
ML_PREDICTION_CONFIDENCE = Histogram(
    "ml_prediction_confidence",
    "Confidence score distribution for ML category predictions",
    buckets=[0.2, 0.4, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0],
)


class PredictRequest(BaseModel):
    description: str = Field(..., min_length=1, max_length=255)


class PredictResponse(BaseModel):
    category_id: int
    confidence: float


@app.get("/health")
def health_check():
    """Report service health and whether a champion model is loaded."""
    return {
        "status": "ok",
        "model_loaded": _model is not None,
        "model_uri": MODEL_URI,
    }


@app.post("/reload")
def reload_model():
    """Re-fetch the @champion model from MLflow into memory without restarting."""
    load_champion_model()
    if _model is None:
        raise HTTPException(
            status_code=503,
            detail="Failed to reload @champion model from MLflow.",
        )
    return {
        "status": "reloaded",
        "model_loaded": True,
        "model_uri": MODEL_URI,
    }


@app.post("/predict", response_model=PredictResponse)
def predict_category(payload: PredictRequest):
    """Predict transaction category_id and confidence from description."""
    if _model is None:
        load_champion_model()

    if _model is None:
        raise HTTPException(
            status_code=503,
            detail="No champion model registered in MLflow yet. Run ml_service/train.py first.",
        )

    text = [payload.description.strip()]
    pred_id = int(_model.predict(text)[0])
    confidence = 1.0
    if hasattr(_model, "predict_proba"):
        probs = _model.predict_proba(text)[0]
        confidence = round(float(max(probs)), 4)

    ML_PREDICTIONS_TOTAL.labels(category_id=str(pred_id)).inc()
    ML_PREDICTION_CONFIDENCE.observe(confidence)

    return PredictResponse(category_id=pred_id, confidence=confidence)
