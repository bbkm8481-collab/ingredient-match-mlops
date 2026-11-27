# Learning guide: IngredientMatch from zero to hero

This guide explains **every file, every command, and every concept** in the project, in the
order data flows through it. Read a section, run the matching stage in
[stages.md](stages.md), then do the "Try it" exercise. By the end you should be able to
rebuild the project from memory and defend every design decision in an interview.

## 1. The big picture

```text
           BUILD TIME (Docker build / CI)                     RUN TIME (Azure)
 USDA zip --> download.py --> preprocess.py --> train.py --> model.joblib --> FastAPI --> Streamlit --> user
 (public)     checksum        validate/clean    TF-IDF +     + metadata       /similar    UI
                                                MLflow                        /health /metrics

 DELIVERY:  git push --> CI (lint, test, train, build, smoke) --> Deploy (GHCR image -> OIDC -> Container Apps)
 OPERATE:   Azure Monitor metrics/alerts/dashboard, budget emails, rollback workflow, drift check
```

The MLOps lifecycle you are demonstrating: **data -> model -> package -> test -> release ->
deploy -> observe -> roll back -> retrain on new data**. Each stage leaves evidence
(hashes, MLflow runs, CI logs, image digests, metrics) so a reviewer can verify claims.

## 2. Core concepts in plain words

| Concept | One-line meaning | Where you see it |
|---|---|---|
| Reproducibility | Same inputs always give the same outputs | Pinned URL + SHA-256, sorted JSON, model version hash |
| Checksum (SHA-256) | A fingerprint of file bytes; any change gives a different value | `configs/data.json`, `metadata.json` |
| Data contract | Rules data must satisfy before use (units, ranges, required fields) | `preprocess.py` |
| TF-IDF | Turns text into numbers that weight rare character patterns higher | name lookup in `recommender.py` |
| Cosine similarity | Angle between two vectors: 1 = same direction, 0 = unrelated | nutrition ranking |
| Feature scaling | Puts features on comparable scales so one does not dominate | `log1p` + `StandardScaler` |
| Experiment tracking | Recording params, metrics, and artifacts for every training run | MLflow in `train.py` |
| ASGI / lifespan | Python async web standard; lifespan runs code once at startup | `api/main.py` loads the model |
| Middleware | Code wrapped around every request | `api/metrics.py` timing and counting |
| Counter / Histogram | Prometheus metric types: totals vs distributions (for percentiles) | `/metrics` |
| Label cardinality | Each unique label value creates a new time series; keep it bounded | route names only, never user text |
| Multi-stage build | Build tools in early stages, only runtime files in the final image | `Dockerfile` |
| Non-root container | Limits damage if the app is compromised | `USER 10001` |
| CI vs CD | CI checks every change; CD ships approved changes automatically | `ci.yml`, `deploy.yml` |
| OIDC federation | CI proves its identity with a short-lived token instead of a stored password | `azure/login`, `iam.tf` |
| Infrastructure as Code | Cloud resources declared in files, reviewed, and repeatable | `infra/terraform` |
| Terraform state | Terraform's record of what it created; stored remotely and locked | Azure Storage backend |
| Revision | An immutable snapshot of a Container App's configuration | each deployment |
| Scale to zero | No replicas (and no compute cost) when idle; cold start on next request | `min_replicas = 0` |
| SLI / alert | A measured signal (errors, latency) and a rule that notifies on breach | `monitoring.tf` |
| Drift | Data distribution changes over time; PSI measures how much | `monitoring/drift.py` |

## 3. File-by-file walkthrough

### Project configuration

**`pyproject.toml`** - the single source of Python packaging truth.
- `[project] dependencies`: runtime libraries, pinned with `==` so every build resolves the same direct versions.
- `[project.optional-dependencies]`: extras installed only when needed: `dev` (pytest, ruff, httpx),
  `train` (MLflow, kept out of the API image), `ui` (Streamlit).
- `[tool.setuptools.packages.find] where = ["src"]`: the "src layout" prevents accidentally
  importing un-installed code. `[tool.ruff]` and `[tool.pytest.ini_options]` configure lint and tests.
- Try it: run `pip install -e ".[dev]"` and explain what `-e` (editable) means.

**`configs/data.json`** - which USDA release to use, its URL, SHA-256, and the JSON file inside the zip.
Changing data is a reviewed code change, not a silent download of "latest".

**`configs/model.json`** - model settings (`min_name_score`, features, `algorithm_version`).
Settings are data, so the same code can be retrained with different settings and tracked.

**`.gitignore` / `.dockerignore`** - what never enters Git (data, models, state, secrets) and
what never enters the Docker build context. `.dockerignore` starts with `**` (ignore everything)
and then re-includes only what the build needs: a smaller, safer, faster build.

**`.gitattributes`** - forces Linux line endings for shell scripts and YAML so they run on
Linux CI even when edited on Windows.

### Data stage: `src/ingredient_match/data/`

**`download.py`** - downloads the pinned USDA archive safely.
- Allows only HTTPS from `fdc.nal.usda.gov` (no arbitrary URLs).
- Streams to a temporary file with a 20 MiB limit, checks SHA-256, then atomically renames.
  A failed or tampered download never replaces a good file.
- Re-running verifies the cached file instead of downloading again (idempotent).
- Try it: change one character of the expected hash in a copy of `data.json` and run with
  `--config` pointing to the copy. Read the error.

**`preprocess.py`** - converts USDA JSON into a clean, validated dataset.
- Selects nutrients by **USDA ID** (1003 protein, 1004 fat, 1005 carbohydrate, 1079 fiber,
  1093 sodium, energy 2047/1008/2048) because display names can change; IDs do not.
- Checks units (g, mg, kcal), duplicates, non-finite and negative values.
- Real-data lesson: "carbohydrate by difference" is *calculated* (100 minus other components),
  so measurement error makes it slightly negative for 10 meats and fish (down to -0.705 g).
  Values down to -1 g become 0 and are **recorded** in the manifest; anything else fails loudly.
- Missing fiber/sodium stay `null` (unknown is not zero). Foods missing core macros are excluded
  and listed in the manifest with the reason.
- Output is sorted and serialized deterministically, so the dataset hash is identical on every machine.
- Try it: open `data/processed/ingredients.json`, find `adjusted_to_zero` and `excluded`.

### Model stage: `src/ingredient_match/modeling/`

**`recommender.py`** - the model.
- `Food` and `ModelConfig` are Pydantic models: typed, validated records (`extra="forbid"`
  rejects unexpected fields; `allow_inf_nan=False` rejects NaN).
- Name lookup: character 3-5-gram TF-IDF ("app", "appl", "apple"...) tolerates typos and
  word order. Scores below `min_name_score` return "no confident match" instead of a wrong guess.
- Nutrition vectors: `log1p` compresses large values, `StandardScaler(with_mean=False)` balances
  features, `normalize` makes cosine similarity a dot product.
- Explanation: each feature's contribution is the product of the two normalized values; the
  contributions sum to the similarity score, so the UI can show *why* two foods are similar.
- Try it: in a Python shell, load the model and call `model.similar("broccoli", 3)`.

**`train.py`** - trains, evaluates a sanity metric, and tracks with MLflow.
- Model version = first 16 hex chars of SHA-256(dataset hash + config + scikit-learn version):
  identical inputs give identical versions (content addressing).
- Refuses to overwrite an existing artifact directory (immutable versions).
- Logs params, metrics, tags (git commit, dataset release), and the artifact to MLflow.
- `self_description_retrieval` checks that each food's own name finds itself. It is a pipeline
  sanity check, **not** a measure of recommendation quality (see the model card).

**`artifacts.py`** - loads the model only if its SHA-256 matches `metadata.json`.
joblib uses pickle, which can execute code, so only load artifacts you built yourself.

### Serving stage: `src/ingredient_match/api/`

**`schemas.py`** - request and response contracts. `ingredient` 1-200 chars, `top_k` 1-10 and
`strict=True` (so `true` is not silently treated as 1). FastAPI turns violations into HTTP 422
and documents everything at `/docs` automatically.

**`main.py`** - the FastAPI app factory `create_app()`.
- Lifespan loads the model once at startup; a missing or corrupt model stops startup
  (fail fast) instead of serving errors.
- `/similar` maps "no match" to 404 and invalid input to 422.
- `/health` returns model version, food count, and `git_commit` (from the image). The deploy
  script compares `git_commit` to prove the *new* image is serving.
- The factory accepts a model, so tests inject a tiny fake model without files.

**`metrics.py`** - pure ASGI middleware recording three metrics per request:
`ingredient_http_requests_total{route,status}`, `ingredient_http_request_duration_seconds{route}`
(histogram for p50/p99), `ingredient_http_errors_total{route,kind}`. Unknown paths become `other`
so attackers cannot create unlimited time series. Unhandled exceptions are logged and counted as 500.

### Monitoring code: `src/ingredient_match/monitoring/drift.py`

Population Stability Index (PSI): bucket the reference data into 10 quantile bins, compare the
share of new data in each bin. PSI < 0.1 stable, 0.1-0.2 watch, > 0.2 investigate. It also flags
changes in the missing-value rate. Used by `.github/workflows/drift.yml` to compare USDA releases.

### UI: `ui/app.py`

Streamlit re-runs the script top to bottom on every interaction. The form calls `POST /similar`
with timeouts, shows friendly errors for 404/422/connection failures, and renders the comparison
table, a contribution bar chart, and a link to the USDA record. `API_URL` comes from the environment.

### Tests: `tests/`

| File | What it proves |
|---|---|
| `conftest.py` | Shared fixture: a 4-food synthetic model (fast, no downloads) |
| `test_data.py` | Missing is not zero, energy preference, carbohydrate rule, invalid values, checksum/caching, deterministic output |
| `test_model.py` | Ranking excludes the source and zero vectors, explanation sums to score, errors are explicit, artifact tampering is detected |
| `test_api.py` | Health/commit, prediction, 404/422 cases, metrics are recorded, server errors are counted |
| `test_drift.py` | No drift on identical data, drift on shifted/constant data and on missingness changes |

Good tests check behaviour that would break silently, not implementation details.

### Containers

**`Dockerfile`** (one file, several stages):
1. `base`: Python 3.11 slim with safe environment defaults.
2. `api-deps`: installs the package and runtime dependencies into `/opt/venv`.
3. `trainer`: adds MLflow, downloads USDA, preprocesses, trains. **Its tools never reach production.**
4. `api`: copies only the virtualenv and the model, creates user 10001, sets `APP_GIT_COMMIT`,
   a `HEALTHCHECK`, and runs one Uvicorn worker.
5. `ui-deps` / `ui`: Streamlit image, also non-root.

**`compose.yaml`** - runs API and UI locally with a read-only filesystem, dropped Linux
capabilities, and ports bound to `127.0.0.1` only. The `monitoring` profile adds Prometheus and Grafana.

**`monitoring/prometheus.yml`** scrapes `api:8080/metrics` every 15 s.
**`monitoring/grafana/...`** provisions the Prometheus data source and a dashboard (request rate,
p50/p99 latency, error rate) automatically, so the dashboard itself is code.

### CI/CD: `.github/workflows/`

**`ci.yml`** (pull requests and pushes to main): install -> `ruff check` -> `pytest` -> real
training -> upload MLflow evidence -> build API image -> start it and check `/health` (including
the commit SHA) and `/similar` -> build and start the UI image -> `terraform validate` for both
Terraform folders. No cloud credentials are available to this workflow.

**`deploy.yml`** (after CI succeeds on main): `publish` pushes API/UI images tagged with the
commit SHA to GHCR (free for public images). `deploy` runs only when `DEPLOY_ENABLED=true`, logs in
to Azure with OIDC, and runs `scripts/deploy_azure.sh` for the API, then the UI. Images are deployed
by **digest** (`@sha256:...`), which can never change, unlike tags.

**`rollback.yml`** (manual): choose `api` or `ui` and a known-good commit SHA; it validates the
input, checks the image exists, and redeploys it with the same verification.

**`drift.yml`** (weekly, optional): compares the pinned release with a candidate release and fails
(exit code 2) on drift so a human reviews it. It never retrains or deploys automatically.

**`pages.yml`**: publishes `portfolio/` to GitHub Pages.

**`scripts/deploy_azure.sh`**: records the current image, updates the Container App, waits until the
new revision is ready, checks `/health` (and the commit SHA plus a real prediction for the API), and
on any failure restores the previous image automatically.

### Infrastructure: `infra/`

**`bootstrap/main.tf`** (run once): resource group, storage account (TLS 1.2, no public blobs,
versioning, soft delete, `prevent_destroy`), and a private container for Terraform state.

**`terraform/versions.tf`**: Terraform and AzureRM versions (pinned to 4.81.x), the remote state
backend, and explicit resource provider registration.

**`terraform/variables.tf`**: inputs with validation (budget must be a whole positive number,
images must come from GHCR). GitHub owner/repository IDs are public and used for the OIDC subject.

**`terraform/main.tf`**: resource group, Log Analytics (30-day retention, 0.5 GB/day cap), the
Container Apps environment, and the API and UI apps: 0.5 vCPU / 1 GiB, 0-2 and 0-1 replicas, HTTP
scale rule, startup/readiness/liveness probes, HTTPS ingress. `ignore_changes` on the image hands
image ownership to CI after the first apply.

**`terraform/iam.tf`**: user-assigned managed identity, a federated credential that trusts only
GitHub tokens whose subject is this repository's `production` environment, and `Contributor`
on the app resource group only.

**`terraform/monitoring.tf`** + **`dashboard.json.tftpl`**: email action group, 5xx alerts for
both apps, an API latency alert, and an Azure Portal dashboard rendered from a template.

**`terraform/budget.tf`**: monthly subscription budget emailing at 50%/90% actual and 100% forecast.

**`terraform/outputs.tf`**: URLs and the three IDs GitHub needs.

### Scripts and docs

- `scripts/smoke_test.ps1`: calls `/health` and `/similar`, prints the result, fails loudly.
- `scripts/load_test.js`: k6 test, 5 virtual users for 60 s, thresholds p99 < 1 s and < 1% errors.
- `docs/*.md`: runbook, deployment, operations, architecture, data contract, model card, results.
- `portfolio/`: a static one-page site for recruiters.

## 4. Command glossary

| Command | What each part means |
|---|---|
| `py -3.11 -m venv .venv` | Use Python 3.11 to run the `venv` module, creating an isolated environment in `.venv` |
| `.\.venv\Scripts\python.exe -m pip install -e ".[dev,train,ui]"` | Install this project in editable mode plus three optional extras into the venv |
| `python -m ingredient_match.data.download` | Run a module as a script (`-m` uses the installed package path) |
| `Get-FileHash file` | PowerShell SHA-256 of a file, to compare with the expected hash |
| `pytest` / `pytest tests\test_data.py` | Run all tests / one file; `-q` (quiet) is set in `pyproject.toml` |
| `ruff check .` | Lint every Python file: errors, import order, modern syntax, likely bugs |
| `mlflow ui --backend-store-uri sqlite:///mlruns.db` | Start the MLflow web UI reading the local SQLite tracking database |
| `uvicorn ingredient_match.api.main:app --port 8000` | Start the ASGI server with the `app` object from that module |
| `docker compose up --build -d` | Build images if needed, start services detached (in the background) |
| `docker compose ps` / `logs --tail 100` / `down` | Status / last log lines / stop and remove containers |
| `docker compose --profile monitoring up -d` | Also start services tagged with the `monitoring` profile |
| `docker compose exec api id` | Run `id` inside the running API container (shows the user) |
| `git switch -c branch` | Create and switch to a new branch |
| `git add .` / `commit -m` / `push -u origin main` | Stage changes / record them / upload and set the upstream branch |
| `az login` / `az account set --subscription` | Sign in to Azure / choose which subscription commands use |
| `terraform init` | Download providers and connect to the state backend (`-backend-config` fills its settings) |
| `terraform plan -out main.tfplan` | Show what would change and save exactly that plan |
| `terraform apply main.tfplan` | Execute the saved plan (no surprises between plan and apply) |
| `terraform output -raw api_url` | Print one output value without quotes |
| `terraform validate` | Check syntax and internal consistency without touching the cloud |
| `az containerapp update --image` | Create a new revision with a different image |
| `az containerapp show --query ... -o tsv` | Read one property using a JMESPath query, printed as plain text |
| `docker run ... grafana/k6 run -` | Run the k6 load test script read from standard input |

## 5. Interview questions you can now answer

1. *Why train inside the Docker build?* The image is a self-contained, versioned unit: code, model,
   and dependencies always match; there is no runtime dependency on USDA or MLflow.
2. *How do you know which model is in production?* `/health` returns `model_version` (content hash)
   and `git_commit`; MLflow has the run with the same `model_version` tag; the image digest is in the
   deploy summary.
3. *How does deployment avoid downtime and bad releases?* Single revision mode keeps the old
   revision serving until the new one is ready; the script verifies health, commit, and a real
   prediction, and restores the previous image on failure. A manual rollback workflow exists too.
4. *Why OIDC instead of a service principal secret?* No long-lived secret to leak or rotate; Azure
   trusts only tokens for this repository's production environment.
5. *How do you keep costs near zero?* Scale to zero, small CPU/memory, free GHCR public images, capped
   log ingestion, budget alerts; and you can show the actual monthly bill.
6. *What are the model's limits?* Macro-only similarity, 323 foods, name-matching heuristics, and no
   labelled relevance evaluation yet (see the model card). Knowing limits is a senior skill.
7. *Why are metrics labels limited?* Unbounded labels (like raw user input) explode Prometheus memory
   and cost.
8. *What would you do next?* Add labelled relevance evaluation, OpenTelemetry traces, a canary
   rollout with traffic splitting, image signing, and lock files for transitive dependencies.

## 6. Break-it-on-purpose exercises

1. Make a test fail (change an expected value), push a branch, and watch CI block the PR.
2. Change `/health` to return `"status": "broken"` on a branch, deploy it in a test subscription,
   and watch the deploy script roll back. (Never test on a live demo you are sharing.)
3. Delete `artifacts/model/metadata.json` and start the API: observe fail-fast startup.
4. Send 20 invalid requests and watch `ingredient_http_errors_total{kind="client"}` in Grafana.
5. Lower the k6 p99 threshold to 1 ms and see thresholds fail with a non-zero exit code.
6. Run the drift check against a dataset where you multiply all fat values by 3 and read the PSI.
