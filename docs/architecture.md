# Architecture and trust boundaries

## Components

```mermaid
flowchart TB
  subgraph Build[Docker build: trainer stage]
    D1[download.py<br/>HTTPS allowlist + SHA-256] --> D2[preprocess.py<br/>units, ranges, missing values]
    D2 --> D3[train.py<br/>TF-IDF + scaled cosine]
    D3 --> D4[model.joblib + metadata.json<br/>version = hash of data+config+library]
  end
  subgraph Runtime[Azure Container Apps environment]
    UI[Streamlit UI<br/>0-1 replicas] -->|HTTPS POST /similar| API[FastAPI<br/>0-2 replicas]
  end
  D4 -->|copied into API image| API
  API --> AM[Azure Monitor platform metrics]
  AM --> Alerts[Alert rules -> email]
  AM --> Dash[Portal dashboard]
  API -.->|/metrics, local only| Prom[Prometheus + Grafana]
```

## Data and training

The download accepts only HTTPS from `fdc.nal.usda.gov`, enforces a size limit, verifies the
pinned SHA-256, and replaces the archive atomically. Preprocessing re-verifies the hash, reads
one named member from the zip without extracting paths, validates nutrients by USDA ID and unit,
and writes rows plus a manifest atomically and deterministically. Small negative calculated
carbohydrate values (>= -1 g) become 0 and are listed in the manifest; other invalid values fail.

Training is part of the Docker build, so the image always contains the exact model it serves.
MLflow records the run in CI (uploaded as an artifact) and locally. Model artifacts are immutable:
training refuses to overwrite an existing directory.

## Serving

The API loads a checksum-verified model during startup and fails fast if it cannot. One Uvicorn
worker per container keeps in-process metrics consistent; Container Apps scales horizontally.
The UI calls the API over public HTTPS (server to server; no browser CORS involved). Neither
service stores user queries. Unexpected errors return 500, are logged, and are counted.

## Delivery

```mermaid
sequenceDiagram
  participant Dev as Developer
  participant GH as GitHub Actions
  participant GHCR as GHCR
  participant AZ as Azure
  Dev->>GH: pull request
  GH->>GH: CI (lint, test, train, build, smoke, terraform validate)
  Dev->>GH: merge to main
  GH->>GH: CI on main
  GH->>GHCR: publish api/ui images tagged with commit SHA
  GH->>AZ: OIDC token exchange (production environment only)
  GH->>AZ: update API image by digest, wait for ready revision
  GH->>AZ: verify /health commit + /similar, else restore previous image
  GH->>AZ: update UI image, verify, else restore
```

CI has no cloud credentials. Only the `deploy` and `rollback` jobs, running in the protected
`production` environment on `main`, can obtain an Azure token. The identity is `Contributor` on the
application resource group only; it cannot change the budget, the state storage, or anything else.

Terraform owns infrastructure; CI owns the running image (`ignore_changes` on the image). API and UI
are updated sequentially, not atomically, so API changes must stay backward compatible.

## Deliberate limits

- Portfolio-grade production practices, not a high-assurance system: no authentication, rate
  limiting, WAF, private networking, or multi-region failover.
- No hosted MLflow server or registry; versions are content hashes recorded in MLflow runs.
- Direct dependencies are pinned; transitive dependencies and base images are not locked by digest.
- Cloud latency monitoring uses Azure's average response time; percentiles come from k6 and local Prometheus.
- Drift monitoring compares datasets (USDA releases), not live user queries.
