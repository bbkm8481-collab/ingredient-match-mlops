# Verified results and resume evidence

Fill this page only with numbers you measured. Link the evidence (CI run, k6 JSON, screenshot,
billing report) so a recruiter can verify each claim.

| Metric | Result | How to measure | Evidence link |
|---|---|---|---|
| Foods served | 323 of 365 (verified during development) | Preprocess log / `/health` `food_count` | |
| Unit tests | _pending_ (expected 23 passed) | CI `test` job | |
| API image size | _pending_ | CI log `API image bytes` / 1,048,576 = MiB | |
| UI image size | _pending_ | CI log `UI image bytes` | |
| Warm p99 latency (local) | _pending_ | k6, 5 VUs x 60 s, `reports/k6-local.json` | |
| Warm p99 latency (Azure) | _pending_ | k6 against `api_url`, note region | |
| Error rate under load | _pending_ | k6 `http_req_failed` | |
| Cold start | _pending_ | `Measure-Command` after replicas = 0 | |
| Deploy duration | _pending_ | Deploy workflow run time | |
| Rollback time | _pending_ | Rollback workflow start to "serving commit" | |
| Monthly cloud cost | _pending_ | Cost Management, full calendar month, resource group filter | |
| Live URL | _pending_ | Terraform `ui_url`, tested in a browser | |

Docker's image size is the uncompressed local size; label it that way.

## Resume bullet templates

Replace every bracket with a measured value, or delete the bullet.

- Built and deployed **IngredientMatch**, an end-to-end MLOps application recommending nutritionally
  similar foods from **323 validated USDA records**, using FastAPI, Streamlit, scikit-learn, and MLflow
  on Azure Container Apps.
- Automated CI/CD with GitHub Actions: linting, **[23] unit tests**, in-pipeline training, container
  smoke tests, and keyless OIDC deployment to Azure with health verification and automatic rollback.
- Provisioned scale-to-zero infrastructure with Terraform (Container Apps, managed identity,
  Log Analytics, alerts, dashboard, budget) at **[currency + amount] per month**.
- Instrumented Prometheus metrics and Azure Monitor alerts; measured **[p99] ms p99 latency** at
  **[~5] requests/second** with **[0]% errors** using k6, and a **[x] s** cold start.
- Reduced the API image to **[size] MiB** with a multi-stage, non-root Docker build that keeps
  training dependencies out of production; restored a known-good release in **[time]** in a rollback drill.
