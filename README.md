# IngredientMatch

[![CI](https://github.com/bbkm8481-collab/ingredient-match-mlops/actions/workflows/ci.yml/badge.svg)](https://github.com/bbkm8481-collab/ingredient-match-mlops/actions/workflows/ci.yml)
[![Deploy](https://github.com/bbkm8481-collab/ingredient-match-mlops/actions/workflows/deploy.yml/badge.svg)](https://github.com/bbkm8481-collab/ingredient-match-mlops/actions/workflows/deploy.yml)

Type a food ingredient and get the most similar USDA foods with a per-100 g nutrition
comparison. The model is deliberately simple and explainable; the project showcases the
**engineering around it**: reproducible data, experiment tracking, tests, containers,
CI/CD, infrastructure as code, keyless cloud deployment, monitoring, rollback, and cost control.

> **Status:** code complete. Run it first on your personal laptop by following
> [docs/stages.md](docs/stages.md). Replace the links below only after you verify them.

- **Live app:** _pending deployment_ (Terraform output `ui_url`)
- **API docs:** _pending deployment_ (`<api_url>/docs`)
- **Portfolio page:** _pending_ (`https://bbkm8481-collab.github.io/ingredient-match-mlops/`)
- **Results:** [docs/portfolio-results.md](docs/portfolio-results.md) (measured numbers only)

## Architecture

```mermaid
flowchart LR
  subgraph Data_and_model[Data and model - built inside the Docker image]
    USDA[USDA FoodData Central snapshot<br/>SHA-256 pinned] --> Prep[Validate + clean<br/>323 of 365 foods]
    Prep --> Train[TF-IDF name lookup +<br/>cosine over macros]
    Train --> MLflow[(MLflow run:<br/>params, metrics, artifact)]
  end
  subgraph GitHub
    PR[Pull request] --> CI[CI: ruff, pytest, train,<br/>Docker build + smoke tests,<br/>terraform validate]
    CI -->|main only| Publish[Publish images to GHCR]
    Publish --> Deploy[Deploy with OIDC<br/>verify or auto-rollback]
  end
  subgraph Azure[Azure - Terraform managed]
    UI[Streamlit UI<br/>Container App] --> API[FastAPI API<br/>Container App]
    API --> Mon[Azure Monitor metrics,<br/>alerts, dashboard]
    Budget[Monthly budget alerts]
  end
  User((User)) --> UI
  Deploy --> API
  Deploy --> UI
```

## What is inside

| Area | Implementation |
|---|---|
| Data | Checksum-pinned USDA Foundation Foods (Dec 2025), validated units, missing values kept as `null`, deterministic output |
| Model | Character TF-IDF to resolve the name, cosine similarity over scaled protein/fat/carbohydrate, per-feature explanation |
| Tracking | MLflow params, metrics, tags, and model artifact; content-derived model version |
| API | FastAPI `/similar`, `/health`, `/metrics` (Prometheus format), strict input validation |
| UI | Streamlit app calling the API |
| Tests | 23 focused pytest tests (data, model, API, metrics, drift) |
| Containers | Multi-stage Dockerfile, training stage excluded from runtime, non-root user |
| CI/CD | GitHub Actions: PR checks, publish to GHCR, keyless Azure deploy, verification, auto-rollback, manual rollback |
| Cloud | Azure Container Apps (scale to zero), Log Analytics, managed identity + OIDC federation |
| IaC | Terraform with remote state in Azure Storage; budget, alerts, and dashboard as code |
| Monitoring | Azure Monitor alerts + dashboard; local Prometheus + Grafana dashboard |
| Drift | Population stability index and missingness check between USDA releases |

## Run locally (personal laptop, Docker Desktop)

```powershell
git clone https://github.com/bbkm8481-collab/ingredient-match-mlops.git
Set-Location ingredient-match-mlops
docker compose up --build -d
.\scripts\smoke_test.ps1
```

Open <http://localhost:8501> (UI), <http://localhost:8000/docs> (API), and
<http://localhost:8000/metrics> (metrics). Add Prometheus and Grafana with
`docker compose --profile monitoring up -d`, then open <http://localhost:3000>.
Stop everything with `docker compose --profile monitoring down`.

## Documentation map

| Read this | When |
|---|---|
| [docs/learning-guide.md](docs/learning-guide.md) | **Start here to learn**: every file, command, and concept explained |
| [docs/stages.md](docs/stages.md) | **Runbook**: every command, expected output, and common errors, stage by stage |
| [docs/deployment.md](docs/deployment.md) | Azure identity, permissions, GitHub settings, rollback, troubleshooting |
| [docs/operations.md](docs/operations.md) | Monitoring, alerts, load testing, cost control, drift, teardown |
| [docs/architecture.md](docs/architecture.md) | Design and trust boundaries |
| [docs/data.md](docs/data.md) / [docs/model-card.md](docs/model-card.md) | Data contract and model limitations |

## Key design decisions

| Decision | Why | Trade-off |
|---|---|---|
| Train during the Docker build | The image contains exactly the model it serves; no runtime download | Builds need internet access to USDA |
| Content-derived model version | Same data + config + library version gives the same version | Code changes need an `algorithm_version` bump |
| MLflow locally/CI, no tracking server | Traceability with zero hosting cost | No shared team registry |
| GHCR public images instead of Azure Container Registry | Free for public images; no registry password in Azure | Image is public (only public code and data) |
| Container Apps `min_replicas = 0` | Near-zero idle cost | Cold start on the first request |
| OIDC federation, no client secret | Nothing long-lived to leak; trust limited to this repo + `production` environment | One-time identity setup |
| Single revision mode + scripted verification | Old revision keeps serving until the new one is ready; script checks the commit and auto-reverts | Not a gradual canary |
| Azure platform metrics in the cloud | Collected for every replica, even after scale-to-zero | Average response time only; p99 comes from k6 |

## Cost (check current prices before deploying)

Designed to stay inside free allowances for portfolio traffic, but **not guaranteed to be zero**.
Container Apps consumption plan includes a monthly free grant per subscription (180,000
vCPU-seconds, 360,000 GiB-seconds, 2 million requests at the time of writing). Log Analytics
ingestion is capped at 0.5 GB per day. Metric alert rules and the state storage account cost
a small amount. A subscription budget emails you at 50% and 90% actual and 100% forecast;
**budgets never stop spending**. Details: [docs/operations.md](docs/operations.md#cost-control).

## Security notes

No secrets are stored in the repository. GitHub Actions uses OIDC; the deploy identity is
`Contributor` on the application resource group only. The API is public and unauthenticated by
design (read-only public data) and has input limits, but no rate limiting or WAF. Model files
are loaded with joblib after a checksum check; never load model files from untrusted sources.

## Data attribution

U.S. Department of Agriculture, Agricultural Research Service. FoodData Central: Foundation
Foods, release 2025-12-18. Public domain. Nutrition similarity is not dietary, allergy, or
medical advice.
