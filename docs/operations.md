# Operations: monitoring, load testing, cost, drift, teardown

## Health and logs

```powershell
$Api = terraform -chdir=infra/terraform output -raw api_url
Invoke-RestMethod "$Api/health"
az containerapp logs show -n ingredient-match-api -g rg-ingredient-match --type console --tail 50
az containerapp revision list -n ingredient-match-api -g rg-ingredient-match -o table
```

`/health` returns `status`, `model_version`, `food_count`, and `git_commit`. It means "the model
loaded"; it does not call any external service (there is none at runtime).

## Two monitoring layers

| Layer | Where | Metrics | Why |
|---|---|---|---|
| Azure platform metrics | Azure Monitor (cloud) | `Requests` by `statusCodeCategory`, `ResponseTime` (average ms), `Replicas` | Collected by Azure for every replica, even with scale to zero; no collector to run or pay for |
| Application Prometheus metrics | `/metrics` → local Prometheus + Grafana | request count, latency histogram (p50/p99), errors by route and kind | Standard Prometheus skills; precise percentiles |

Application metrics are per replica and reset on restart. Scraping the public cloud URL hits a
random replica and wakes the app, so the cloud setup intentionally does not scrape `/metrics`.

### Azure alerts (Terraform)

| Alert | Condition | Severity |
|---|---|---|
| `alert-ingredient-match-api-5xx` | More than 5 HTTP 5xx in 5 minutes | 2 |
| `alert-ingredient-match-ui-5xx` | More than 5 HTTP 5xx in 5 minutes | 2 |
| `alert-ingredient-match-api-latency` | Average response time > 2000 ms over 15 minutes | 3 |

Alerts email the action group. With no traffic there is no data and no alert; an outage
during idle periods is detected on the next request. To test notifications: Azure Portal →
Monitor → Alerts → Action groups → `ag-ingredient-match` → **Test**.

### Local Prometheus + Grafana

```powershell
docker compose --profile monitoring up -d --build
1..50 | ForEach-Object { Invoke-RestMethod http://localhost:8000/similar -Method Post -ContentType application/json -Body '{"ingredient":"apple","top_k":5}' | Out-Null }
Start-Process http://localhost:9090/targets
Start-Process http://localhost:3000/d/ingredient-match
```

Prometheus targets page shows `ingredient-match-api` **UP**. Grafana (anonymous viewer) shows request
rate, p50/p99 latency, errors, and server error ratio. Useful PromQL:

```promql
sum by (route, status) (rate(ingredient_http_requests_total[1m]))
histogram_quantile(0.99, sum by (le) (rate(ingredient_http_request_duration_seconds_bucket{route="/similar"}[5m])))
sum(rate(ingredient_http_errors_total{kind="server"}[5m]))
```

Grafana's default admin login is only reachable on `127.0.0.1`; change the password if you sign in.

## Load testing (measure, never invent, results)

```powershell
New-Item -ItemType Directory -Force reports | Out-Null
# Local Docker API
Get-Content scripts\load_test.js -Raw | docker run --rm -i -e "API_URL=http://host.docker.internal:8000" -v "${PWD}\reports:/results" grafana/k6:0.57.0 run --summary-export=/results/k6-local.json -
# Cloud API (only your own service)
Get-Content scripts\load_test.js -Raw | docker run --rm -i -e "API_URL=$Api" -v "${PWD}\reports:/results" grafana/k6:0.57.0 run --summary-export=/results/k6-cloud.json -
```

The script warms up `/health`, then runs 5 virtual users for 60 seconds (about 5 requests per
second) and fails if p99 > 1000 ms or more than 1% of requests fail. Record date, region, revision,
request count, p50/p95/p99, and failures in `portfolio-results.md`.

Cold start: wait until **Replicas** shows 0 on the dashboard (about 5 minutes idle), then:

```powershell
Measure-Command { Invoke-RestMethod "$Api/health" } | Select-Object TotalMilliseconds
```

Report cold start separately from warm latency.

## Cost control

Check current prices before deploying; they change and vary by region and currency:
[Container Apps](https://azure.microsoft.com/pricing/details/container-apps/),
[Log Analytics / Azure Monitor](https://azure.microsoft.com/pricing/details/monitor/),
[Storage](https://azure.microsoft.com/pricing/details/storage/blobs/),
[GitHub Actions and Packages billing](https://docs.github.com/billing).

What keeps cost low:
- `min_replicas = 0`: no compute charges while idle. The consumption plan includes a monthly free
  grant per subscription (at the time of writing: 180,000 vCPU-seconds, 360,000 GiB-seconds,
  2 million requests). One replica at 0.5 vCPU / 1 GiB uses the vCPU grant after about 100 hours of
  active time per month.
- Public GHCR images: no registry fee. Public repositories get free standard GitHub Actions minutes.
- Log Analytics capped at 0.5 GB/day with 30-day retention.

What can still cost money:
- An open Streamlit tab keeps a WebSocket connection, which can keep the UI replica running. Close tabs.
- Uptime probes or bots hitting the public URL wake the apps.
- Metric alert rules (small monthly charge per rule), state storage, and log ingestion above free allowances.

The budget emails at 50% and 90% of actual spend and 100% of forecast. **Budgets do not stop
resources.** Check **Cost Management → Cost analysis** daily during the first week.

## Dataset drift

Identical data (pipeline check, no drift expected):

```powershell
.\.venv\Scripts\python.exe -m ingredient_match.monitoring.drift --reference data\processed\ingredients.json --current data\processed\ingredients.json
```

Real comparison with a newer USDA Foundation release:
1. Download the candidate zip from <https://fdc.nal.usda.gov/download-datasets/>,
   compute `Get-FileHash <zip>` and note the JSON file name inside.
2. Add a repository variable `CANDIDATE_DATA_CONFIG` with the same four keys as `configs/data.json`
   (`release`, `url`, `sha256` in lowercase, `member`) and `DRIFT_ENABLED` = `true`.
3. Run **Actions → Dataset drift**. The report artifact shows PSI per nutrient. Exit code 2 (failed run)
   means drift needs review; it never retrains or deploys automatically.

Promoting new data is a pull request that changes `configs/data.json`, re-runs CI, and deploys a new
model version.

## Teardown

```powershell
# Stop automatic deployments first
# GitHub: Settings -> Variables -> DEPLOY_ENABLED = false
terraform -chdir=infra/terraform plan -destroy
terraform -chdir=infra/terraform destroy
```

This removes the apps, identity, alerts, dashboard, budget, and logs. The state storage is protected
(`prevent_destroy`); delete it only when you are finished with the project:
remove the `lifecycle` block in `infra/bootstrap/main.tf`, then
`terraform -chdir=infra/bootstrap destroy -var "subscription_id=$SubscriptionId" -var "storage_account_name=$StateAccount"`.
GHCR images remain in GitHub Packages until you delete them.
