# Finance MLOps Tracker

[![CI/CD & DevSecOps Pipeline](https://github.com/rohit5506/finance-mlops-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/rohit5506/finance-mlops-tracker/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Multi--Arch%20(amd64%2Farm64)-2496ED?logo=docker&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-OCI%20ARM64-7B42BC?logo=terraform&logoColor=white)
![Caddy](https://img.shields.io/badge/Caddy-Auto--HTTPS-00ADD8?logo=caddy&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165.0-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16--alpine-4169E1?logo=postgresql&logoColor=white)
![MLflow](https://img.shields.io/badge/MLflow-Model%20Registry-0194E2?logo=mlflow&logoColor=white)
![Prefect](https://img.shields.io/badge/Prefect-3.x-070E10?logo=prefect&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-Grafana-E6522C?logo=prometheus&logoColor=white)

A cloud-hosted, 3-tier **DevSecOps + MLOps** personal finance platform deployed on an **Oracle Cloud Infrastructure (OCI) Always Free ARM64** VM (`Terraform`), fronted by **Caddy** with automatic Let's Encrypt HTTPS (`https://rohitproject2.duckdns.org`). It pairs a FastAPI/Streamlit/PostgreSQL application with multi-arch (`linux/amd64,linux/arm64`) Trivy-gated CI/CD to GHCR, DVC data versioning, MLflow Model Registry (`@champion`), Evidently AI drift detection, Prefect 3.x continuous training with zero-downtime hot-reloading, and Prometheus/Grafana observability.

---

## System Architecture

```mermaid
flowchart TB
    User(["User / Browser"]) -->|"HTTPS :443 (Let's Encrypt)"| Caddy["Caddy 2 Reverse Proxy (Prod) / Nginx (Local :8080)"]

    Caddy -->|"/"| Frontend["Streamlit UI (:8501)"]
    Caddy -->|"/api/* (stripped)"| Backend["FastAPI Backend (:8000, --root-path /api)"]
    Frontend -->|"Internal HTTP"| Backend

    Backend <-->|"SQL / Composite Index"| Postgres[("PostgreSQL 16 (127.0.0.1:5432)")]
    Backend -->|"POST /predict (when category_id omitted)"| MLService["ML Inference Service (:8001)"]

    subgraph CT["Continuous Training & MLOps"]
        Prefect["Prefect 3.x CT Flow (127.0.0.1:4200)"]
        Postgres -->|"Human-verified rows (is_ml_predicted = FALSE)"| Prefect
        Prefect -->|"Evidently AI DataDriftPreset"| DriftReport["HTML Drift Report"]
        Prefect -->|"Train TF-IDF + LogReg & Log Metrics"| MLflow["MLflow Server & Registry (127.0.0.1:5001)"]
        Prefect -->|"Promote @champion & POST /reload"| MLService
        MLflow -.->|"models:/expense-categorizer@champion"| MLService
    end

    subgraph Obs["Observability (SSH Tunnel)"]
        Prometheus["Prometheus (127.0.0.1:9090)"] -->|"/metrics (15s)"| Backend
        Prometheus -->|"/metrics (15s)"| MLService
        Grafana["Grafana (127.0.0.1:3000)"] -->|"PromQL"| Prometheus
    end

    subgraph CICD["IaC & Multi-Arch CI/CD"]
        TF["Terraform (infra/oci/)"] -->|"Provisions VCN + ARM64 VM"| Caddy
        GHA["GitHub Actions (Pytest -> QEMU/Buildx -> Trivy -> GHCR)"] -->|"SSH CD (docker compose pull & up)"| Caddy
    end
```

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Application & SQL** | Python 3.11, FastAPI (`--root-path /api`), Streamlit, PostgreSQL 16 (`alpine`), `psycopg2-binary`, Nginx (local), Caddy 2 (prod HTTPS), pgAdmin 4 |
| **Cloud IaC & DevSecOps** | Terraform (`oracle/oci ~> 9.15`), OCI Always Free ARM64 (`VM.Standard.A1.Flex`, 2 OCPU / 12 GB), DuckDNS, Multi-stage non-root Dockerfiles, GitHub Actions (`amd64/arm64` QEMU + Buildx), Pytest, Aqua Trivy, GHCR, SSH CD |
| **MLOps & Orchestration** | scikit-learn (`TfidfVectorizer` + `LogisticRegression`), DVC 3.x (local remote), MLflow Model Registry (`@champion` alias), Evidently AI, Prefect 3.x |
| **Observability** | `prometheus-fastapi-instrumentator`, `prometheus-client` (`ml_predictions_total`, `ml_prediction_confidence`), Prometheus, Grafana |

---

## Key Engineering Highlights

- **Infrastructure as Code (OCI Always Free ARM64)**: `infra/oci/` provisions a VCN, Internet Gateway, Route Table, Security List (`22`, `80`, `443`), Public Subnet, and Ubuntu 24.04 `aarch64` VM with `cloud-init.yaml` installing Docker & opening `iptables`.
- **Automatic HTTPS & Surface Hardening**: `docker-compose.prod.yml` replaces Nginx with `caddy:2-alpine` (`caddy/Caddyfile`) for automatic Let's Encrypt TLS and uses `ports: !override` to bind `postgres`, `pgadmin`, `mlflow`, `prefect-server`, `prometheus`, and `grafana` to `127.0.0.1` only.
- **Multi-Arch CI/CD with Trivy Gate**: `.github/workflows/ci.yml` runs `pytest`, builds & Trivy-scans `backend`, `frontend`, and `ml_service` (`CRITICAL,HIGH` gate), pushes `linux/amd64,linux/arm64` images to GHCR, and auto-deploys via `appleboy/ssh-action@v1` on `main`.
- **DVC Data Versioning & Champion/Challenger CT**: Datasets are tracked via `.dvc` pointers; Prefect exports `is_ml_predicted = FALSE` rows, runs Evidently drift detection, trains a challenger, promotes `@champion` in MLflow only if `f1_weighted` improves, and triggers `POST /reload` with zero downtime.

---

## Quickstart & Service URLs

### Live Production URLs (OCI VM + Caddy HTTPS)

| Service | URL | Access |
| :--- | :--- | :--- |
| **Live Streamlit App** | https://rohitproject2.duckdns.org | Public HTTPS (`443`) |
| **Live FastAPI Swagger Docs** | https://rohitproject2.duckdns.org/api/docs | Public HTTPS (`443`, `--root-path /api`) |
| **Grafana / MLflow / Prefect** | `http://localhost:{3000,5001,4200}` | Bound to `127.0.0.1` — access via SSH tunnel |

```bash
# Secure SSH tunnel for admin/observability UIs
ssh -L 3000:127.0.0.1:3000 -L 5001:127.0.0.1:5001 -L 4200:127.0.0.1:4200 ubuntu@137.23.38.49
```

### Local Development Setup

```bash
cp .env.example .env
docker compose up --build -d

# Export labeled data, version with DVC, and train initial @champion model
python ml_service/export_data.py
dvc add ml_service/data/transactions.csv && dvc push
python ml_service/train.py
docker compose restart ml_service
```

| Local Service | URL | Credentials / Notes |
| :--- | :--- | :--- |
| **Streamlit Dashboard** (Nginx) | http://localhost:8080 | Local dev UI with **Auto-detect (ML)** |
| **FastAPI Swagger Docs** (Nginx) | http://localhost:8080/api/docs | OpenAPI 3.1.0 docs |
| **pgAdmin 4** | http://localhost:5050 | Configured in `.env` |
| **MLflow Tracking & Registry** | http://localhost:5001 | Experiments & `expense-categorizer@champion` |
| **Prefect 3.x UI** | http://localhost:4200 | Flow runs & task timeline |
| **Prometheus** | http://localhost:9090 | Scrape targets & PromQL |
| **Grafana** | http://localhost:3000 | `admin` / `admin` |

---

## Repository Structure

```text
finance-mlops-tracker/
├── .dvc/                                    # DVC config & local remote pointer (.dvc_remote)
├── .github/workflows/
│   └── ci.yml                               # Pytest, QEMU/Buildx (amd64/arm64), Trivy, GHCR, SSH CD
├── backend/
│   ├── tests/test_api.py                    # FastAPI TestClient unit tests (mocked DB & ML)
│   ├── Dockerfile                           # Multi-stage non-root image (--root-path /api)
│   ├── main.py                              # FastAPI CRUD, analytics, ML fallback & /metrics
│   ├── requirements.txt
│   └── requirements-dev.txt
├── caddy/
│   └── Caddyfile                            # Auto-HTTPS reverse proxy (/api/* -> backend, / -> frontend)
├── db/
│   ├── init.sql                             # Normalized schema, CHECK (amount > 0), composite index
│   └── seed_10k.sql                         # 10,000-row synthetic transaction generator
├── docs/
│   ├── architecture-guide.html              # Interactive visual & animated guide for all levels
│   ├── live-production-example.html         # Step-by-step live production request & CD walkthrough
│   ├── ml-lifecycle-animation.html          # Animated AI drift, training & hot-reload tour
│   └── images/                              # System snapshots (ui, prod_cicd, mlflow, grafana, prefect)
├── frontend/
│   ├── app.py                               # Streamlit dashboard & Auto-detect (ML) form
│   ├── Dockerfile                           # Multi-stage non-root Python 3.11 image
│   └── requirements.txt
├── infra/oci/
│   ├── cloud-init.yaml                      # Installs Docker/Compose & opens 80/443 in iptables
│   ├── compute.tf                           # OCI Always Free ARM64 VM (2 OCPU, 12 GB RAM)
│   ├── network.tf                           # VCN, IGW, Route Table, Security List, Public Subnet
│   ├── outputs.tf                           # vm_public_ip & ssh_command
│   ├── providers.tf                         # Terraform >= 1.6 & oracle/oci ~> 9.15
│   ├── terraform.tfvars.example
│   └── variables.tf
├── ml_service/
│   ├── data/transactions.csv.dvc            # DVC pointer for exported training dataset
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
│   └── nginx.conf                           # Local dev reverse proxy
├── .env.example
├── .gitignore
├── .trivyignore
├── docker-compose.yml                       # Local 10-container stack
└── docker-compose.prod.yml                  # Prod override (Caddy HTTPS, GHCR images, 127.0.0.1 admin)
```

---

## Interactive HTML Guides & Snapshots

- **Complete Visual Architecture Guide**: [`docs/architecture-guide.html`](docs/architecture-guide.html)
- **Live Production Example Walkthrough**: [`docs/live-production-example.html`](docs/live-production-example.html)
- **AI Learning, Drift & Hot-Reload Animation**: [`docs/ml-lifecycle-animation.html`](docs/ml-lifecycle-animation.html)

### System Snapshots

![Live Production Streamlit UI](docs/images/ui.png)
![OCI ARM64 Production & Multi-Arch CI/CD](docs/images/prod_cicd.png)
![MLflow Model Registry (@champion)](docs/images/mlflow.png)
![Grafana Prometheus Explore](docs/images/grafana.png)
![Prefect 3.x Flow Run Timeline](docs/images/prefect.png)
