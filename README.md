# Finance MLOps Tracker

[![CI/CD & DevSecOps Pipeline](https://github.com/rohit5506/finance-mlops-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/rohit5506/finance-mlops-tracker/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165.0-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16--alpine-4169E1?logo=postgresql&logoColor=white)
![MLflow](https://img.shields.io/badge/MLflow-Model%20Registry-0194E2?logo=mlflow&logoColor=white)
![Prefect](https://img.shields.io/badge/Prefect-3.x-070E10?logo=prefect&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-Grafana-E6522C?logo=prometheus&logoColor=white)

A production-style 3-tier **DevSecOps + MLOps** personal finance platform featuring a reverse-proxied FastAPI/Streamlit application, automated Trivy vulnerability gating with GHCR publishing, and an end-to-end machine learning lifecycle powered by DVC, MLflow Model Registry, Evidently AI drift detection, and Prefect 3.x continuous training. Every service is containerized with multi-stage non-root builds, instrumented with Prometheus & Grafana observability, and orchestrated with zero-downtime model hot-reloading.

---

## System Architecture

```mermaid
flowchart TB
    User(["User / Browser"]) -->|":8080"| Nginx["Nginx Reverse Proxy (:80)"]

    Nginx -->|"/"| Frontend["Streamlit UI (:8501)"]
    Nginx -->|"/api/* (stripped)"| Backend["FastAPI Backend (:8000)"]
    Frontend -->|"Internal HTTP"| Backend

    Backend <-->|"SQL / Composite Index"| Postgres[("PostgreSQL 16 (:5432)")]
    Backend -->|"POST /predict (when category_id omitted)"| MLService["ML Inference Service (:8001)"]

    subgraph CT["Continuous Training & MLOps"]
        Prefect["Prefect 3.x CT Flow (expense-categorizer-ct)"]
        Postgres -->|"Human-verified rows (is_ml_predicted = FALSE)"| Prefect
        Prefect -->|"Evidently AI DataDriftPreset"| DriftReport["HTML Drift Report"]
        Prefect -->|"Train TF-IDF + LogReg & Log Metrics"| MLflow["MLflow Server & Registry (:5001 -> :5000)"]
        Prefect -->|"Promote @champion & POST /reload"| MLService
        MLflow -.->|"models:/expense-categorizer@champion"| MLService
    end

    subgraph Obs["Observability"]
        Prometheus["Prometheus (:9090)"] -->|"/metrics (15s)"| Backend
        Prometheus -->|"/metrics (15s)"| MLService
        Grafana["Grafana (:3000)"] -->|"PromQL"| Prometheus
    end
```

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Application & SQL** | Python 3.11, FastAPI, Streamlit, PostgreSQL 16 (`alpine`), `psycopg2-binary`, Nginx, pgAdmin 4 |
| **DevSecOps & CI/CD** | Docker & Docker Compose, Multi-stage non-root Dockerfiles, GitHub Actions, Pytest + `httpx`, Aqua Trivy (`CRITICAL,HIGH` gate), GitHub Container Registry (`ghcr.io`) |
| **MLOps & Orchestration** | scikit-learn (`TfidfVectorizer` + `LogisticRegression`), DVC 3.x (local remote), MLflow Model Registry (`@champion` alias), Evidently AI, Prefect 3.x |
| **Observability** | `prometheus-fastapi-instrumentator`, `prometheus-client` (custom `Counter` & `Histogram`), Prometheus, Grafana (provisioned datasource) |

---

## Key Engineering Highlights

- **Multi-Stage Non-Root Dockerfiles**: `backend/`, `frontend/`, and `ml_service/` all build dependencies in a dedicated `python:3.11-slim` builder stage and copy only `/usr/local` artifacts into a minimal runtime image running as non-root `appuser`.
- **Trivy Vulnerability Gating in CI**: `.github/workflows/ci.yml` runs `pytest` first, then builds `backend`, `frontend`, and `ml_service` images locally (`load: true`), scans each with `aquasecurity/trivy-action@v0.36.0` (`exit-code: "1"` on `CRITICAL,HIGH`), and pushes `latest` + `${{ github.sha }}` tags to GHCR only on `main`.
- **DVC Data Versioning**: `ml_service/export_data.py` extracts labeled transactions from PostgreSQL into `ml_service/data/transactions.csv`, tracked via `transactions.csv.dvc` and pushed to `.dvc_remote` while raw CSVs remain gitignored.
- **Champion vs. Challenger Promotion**: `ml_service/ct_pipeline.py` uses `MlflowClient()` aliases (`@champion`) rather than deprecated registry stages, promoting a newly trained challenger only when its `f1_weighted` score strictly beats the active champion (or when no champion exists).
- **Zero-Downtime Model Hot-Reloading**: Upon promotion, Prefect calls `POST /reload` on `ml_service` (`:8001`), re-fetching `models:/expense-categorizer@champion` into memory without restarting the container.
- **Custom ML Observability**: `ml_service` exposes `/metrics` with `ml_predictions_total` (labeled by `category_id`) and `ml_prediction_confidence` (histogram), scraped every 15s by Prometheus and queried in Grafana.

---

## Quickstart & Service URLs

### 1. Configure Environment & Start the Stack

```bash
cp .env.example .env
docker compose up --build -d
```

### 2. Export Data & Version with DVC

```bash
python ml_service/export_data.py
dvc add ml_service/data/transactions.csv
dvc push
```

### 3. Train & Register the Initial `@champion` Model

```bash
python ml_service/train.py
docker compose restart ml_service
```

### 4. Run Data Drift Report & Prefect CT Flow

```bash
# Generate standalone Evidently AI drift report
python ml_service/drift_report.py

# Run Prefect Continuous Training flow (PowerShell: $env:PREFECT_API_URL="http://localhost:4200/api")
export PREFECT_API_URL="http://localhost:4200/api"
python -c "from ml_service.ct_pipeline import expense_categorizer_ct; expense_categorizer_ct(force_retrain=True)"
```

### Local Service URLs

| Service | URL | Credentials / Notes |
| :--- | :--- | :--- |
| **Streamlit Dashboard** (via Nginx) | http://localhost:8080 | Main UI with **Auto-detect (ML)** category form |
| **FastAPI Swagger Docs** (via Nginx) | http://localhost:8080/api/docs | Interactive OpenAPI docs (`/api` prefix stripped) |
| **pgAdmin 4** | http://localhost:5050 | Configured in `.env` (`PGADMIN_DEFAULT_EMAIL` / `PASSWORD`) |
| **MLflow Tracking & Registry** | http://localhost:5001 | Experiments & `expense-categorizer` `@champion` alias |
| **Prefect 3.x UI** | http://localhost:4200 | Flow runs, task timeline, and promotion logs |
| **Prometheus** | http://localhost:9090 | Scrape targets (`/targets`) & PromQL explorer |
| **Grafana** | http://localhost:3000 | `admin` / `admin` (Prometheus pre-configured) |

---

## Repository Structure

```text
finance-mlops-tracker/
├── .dvc/                                    # DVC config & local remote pointer (.dvc_remote)
├── .github/workflows/
│   └── ci.yml                               # Pytest, Docker Buildx, Trivy scan, GHCR push
├── backend/
│   ├── tests/test_api.py                    # FastAPI TestClient unit tests (mocked DB & ML)
│   ├── Dockerfile                           # Multi-stage non-root Python 3.11 image
│   ├── main.py                              # FastAPI CRUD, analytics, ML fallback & /metrics
│   ├── requirements.txt
│   └── requirements-dev.txt
├── db/
│   ├── init.sql                             # Normalized schema, CHECK (amount > 0), composite index
│   └── seed_10k.sql                         # 10,000-row synthetic transaction generator
├── frontend/
│   ├── app.py                               # Streamlit dashboard & Auto-detect (ML) form
│   ├── Dockerfile                           # Multi-stage non-root Python 3.11 image
│   └── requirements.txt
├── ml_service/
│   ├── data/
│   │   └── transactions.csv.dvc             # DVC pointer for exported training dataset
│   ├── app.py                               # FastAPI inference (:8001), /predict, /reload, /metrics
│   ├── ct_pipeline.py                       # Prefect 3.x CT flow (export -> drift -> train -> promote)
│   ├── Dockerfile                           # Multi-stage non-root Python 3.11 image
│   ├── drift_report.py                      # Evidently AI DataDriftPreset HTML report generator
│   ├── export_data.py                       # PostgreSQL -> CSV exporter
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── train.py                             # TF-IDF + LogisticRegression training & MLflow registry
├── monitoring/
│   ├── prometheus.yml                       # 15s scrape config for backend & ml_service
│   └── grafana/provisioning/datasources/
│       └── prometheus.yml                   # Auto-provisioned Prometheus datasource
├── nginx/
│   └── nginx.conf                           # Reverse proxy (:80 -> /frontend & /api -> backend)
├── .env.example
├── .gitignore
├── .trivyignore
└── docker-compose.yml                       # Full 10-container local stack
```

---

## Screenshots & Interactive Guides

- **Beginner's Visual & Animated Architecture Guide**: [`docs/architecture-guide.html`](docs/architecture-guide.html)
- **AI Learning, Drift & Hot-Reload Animation**: [`docs/ml-lifecycle-animation.html`](docs/ml-lifecycle-animation.html)

### System Snapshots

![Streamlit Dashboard UI](docs/images/ui.png)
![MLflow Model Registry (@champion)](docs/images/mlflow.png)
![Grafana Prometheus Explore](docs/images/grafana.png)
![Prefect 3.x Flow Run Timeline](docs/images/prefect.png)
