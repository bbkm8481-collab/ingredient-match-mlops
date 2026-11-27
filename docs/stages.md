# Runbook: every step, command, and expected output

Follow these stages **on your personal laptop**, in order. Each stage lists:
**Do** (commands), **Expect** (what you should see), and **If it fails** (common errors).
Commands are for Windows PowerShell from the repository root unless stated otherwise.

What was already verified while writing (on real data, standard library only):
the USDA archive checksum, preprocessing (323 of 365 foods kept, deterministic output),
Python syntax of every module, and JSON files. Everything that needs installed packages,
Docker, GitHub, or Azure is verified by you in these stages.

---

## Stage 0: tools and code on the personal laptop

**Do** (install once; skip anything you already have):

```powershell
winget install --id Git.Git -e
winget install --id Python.Python.3.11 -e
winget install --id Docker.DockerDesktop -e
winget install --id Microsoft.AzureCLI -e
winget install --id Hashicorp.Terraform -e
```

Close and reopen PowerShell, start Docker Desktop once, then check:

```powershell
git --version
py -3.11 --version
docker version --format "{{.Server.Version}}"
az version
terraform version
```

**Expect:** `git version 2.x`, `Python 3.11.x`, a Docker server version (for example `28.x`),
JSON containing `"azure-cli": "2.x"`, and `Terraform v1.x`.

Get the code. If the repository on GitHub already contains the project:

```powershell
Set-Location $HOME\Documents
git clone https://github.com/bbkm8481-collab/ingredient-match-mlops.git
Set-Location ingredient-match-mlops
git config --local user.name "Your Name"
git config --local user.email "bbkm8481@gmail.com"
git log --oneline -1
```

**Expect:** one or more commits, for example `a1b2c3d Build IngredientMatch MLOps portfolio`.

If GitHub is still empty, see [Publishing the first commit](#publishing-the-first-commit) at the end.

**If it fails**
1. `py` not found: reinstall Python from python.org with "py launcher" ticked, or use the full path
   to `python.exe` from Python 3.11.
2. `docker version` shows only Client: Docker Desktop is not running. Start it and wait for
   "Engine running".
3. `git clone` asks for a password: public clone needs none; check the URL for typos.

---

## Stage 1: data download and preprocessing

**Do:**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev,train,ui]"
.\.venv\Scripts\python.exe -m ingredient_match.data.download
.\.venv\Scripts\python.exe -m ingredient_match.data.preprocess
(Get-FileHash data\processed\ingredients.json).Hash
.\.venv\Scripts\python.exe -m pytest tests\test_data.py
```

**Expect:**

```text
Successfully installed ... ingredient-match-mlops-0.1.0 ...
INFO Downloaded and verified: data\raw\foundation.zip
INFO Kept 323/365 foods; excluded 42; set 10 small negative carbohydrate values to 0
INFO Missing optional nutrients: {'fiber_g': 163, 'sodium_mg': 5}
INFO Dataset SHA-256: 92c6d42de859434fc377035e88c130bf607efb42615055af52a7d814fdd4f9aa
92C6D42DE859434FC377035E88C130BF607EFB42615055AF52A7D814FDD4F9AA
..........                                                               [100%]
10 passed in 0.xxs
```

Run the two data commands again: the download says `Verified cached archive` and the
dataset hash is identical. That is reproducibility you can demonstrate.

**If it fails**
1. `CERTIFICATE_VERIFY_FAILED` or proxy errors: your network intercepts TLS. Use a normal home
   network; never disable certificate checks.
2. `Downloaded checksum mismatch`: USDA changed or the download was corrupted. Delete only
   `data\raw\foundation.zip` and retry; never edit the pinned hash to "make it pass".
3. `running scripts is disabled`: you typed `Activate.ps1`. You do not need it; call
   `.\.venv\Scripts\python.exe` directly as shown.

---

## Stage 2: training and MLflow tracking

**Do:**

```powershell
.\.venv\Scripts\python.exe -m ingredient_match.modeling.train
Get-Content artifacts\model\metadata.json -TotalCount 20
.\.venv\Scripts\python.exe -m pytest tests\test_model.py
.\.venv\Scripts\mlflow.exe ui --backend-store-uri sqlite:///mlruns.db --host 127.0.0.1 --port 5000
```

**Expect:**

```text
INFO Model 481eedeb61de5d41 saved to artifacts\model; metrics={'training_food_count': 323,
     'self_description_retrieval': 1.0 (or very close), 'nonzero_profile_count': 323}
...
3 passed
```

MLflow may also print database migration lines (`alembic`) and "Creating a new experiment";
that is normal. Open <http://127.0.0.1:5000>: experiment **ingredient-match** has one run with
parameters (data hash, features), metrics, tags (`model_version`, `git_commit`), and the
`model/` artifact. Press Ctrl+C to stop MLflow.

The model version is a hash of data + config + scikit-learn version, so it should match
`481eedeb61de5d41`. If it differs, first compare the dataset hash from Stage 1.

**If it fails**
1. `FileExistsError: Artifact directory already exists`: models are immutable. Train a new
   version with `--output artifacts\model-v2`, or delete `artifacts\model` deliberately.
2. `No module named mlflow`: install the `train` extra (Stage 1 install line).
3. MLflow UI shows no runs: you started it from another folder. Run it from the repository root.

---

## Stage 3: API, metrics, and all tests

**Do** (terminal 1):

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m uvicorn ingredient_match.api.main:app --host 127.0.0.1 --port 8000
```

**Do** (terminal 2, same folder):

```powershell
.\scripts\smoke_test.ps1
(Invoke-WebRequest http://localhost:8000/metrics -UseBasicParsing).Content -split "`n" | Select-String "ingredient_http_requests_total\{"
```

**Expect:**

```text
All checks passed!
.......................                                                  [100%]
23 passed in 2.xxs
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)

Matched food: Apples, ... raw
  0.9xx  <a food with a similar protein/fat/carbohydrate profile>
  ...
PASS: model=481eedeb61de5d41, foods=323, commit=local
ingredient_http_requests_total{route="/health",status="200"} 1.0
ingredient_http_requests_total{route="/similar",status="200"} 1.0
```

Also open <http://localhost:8000/docs> and try `POST /similar` with `{"ingredient": "chicken breast", "top_k": 5}`.
Try an invalid body such as `{"ingredient": ""}`: you get HTTP 422, and `ingredient_http_errors_total` increases.

**If it fails**
1. `Model checksum mismatch` or missing `metadata.json`: finish Stage 2 first; never bypass the checksum.
2. `404 No confident name match`: the name is not in the 323 foods; try `apple`, `chicken`, `broccoli`.
3. `[Errno 10048] address already in use`: another server uses port 8000; stop it or use `--port 8001`
   and `.\scripts\smoke_test.ps1 -ApiUrl http://localhost:8001`.

Stop the API with Ctrl+C before Stage 4.

---

## Stage 4: Docker images and local containers

**Do:**

```powershell
docker compose up --build -d
docker compose ps
.\scripts\smoke_test.ps1
docker image ls --format "{{.Repository}}  {{.Size}}" | Select-String ingredient-match
docker compose exec api id
```

**Expect:** the first build takes several minutes (dependencies, USDA download, training).

```text
NAME                          STATUS
ingredient-match-mlops-api-1  Up (healthy)
ingredient-match-mlops-ui-1   Up (healthy)
PASS: model=481eedeb61de5d41, foods=323, commit=local
ingredient-match-mlops-api  <size>
ingredient-match-mlops-ui   <size>
uid=10001(app) gid=10001(app) groups=10001(app)
```

`id` proves the container does not run as root. Record the image sizes for your results page.
Open <http://localhost:8501> and search for `apple`.

**If it fails**
1. `Cannot connect to the Docker daemon`: start Docker Desktop (Linux containers mode).
2. Build fails during `ingredient_match.data.download`: the build needs internet access to
   fdc.nal.usda.gov; check your network and retry.
3. UI shows "Cannot reach the API": inside Compose the UI must use `http://api:8080`
   (already set); check `docker compose logs api`.

Stop with `docker compose down` when finished.

---

## Stage 5: GitHub Actions (CI, image publishing)

**Do:**

1. Push your code (see [Publishing the first commit](#publishing-the-first-commit) if needed).
2. Open **GitHub → Actions**. Two workflows start: **CI**, then **Deploy** after CI succeeds.
3. Open your GitHub profile → **Packages**. For **ingredient-match-api** and **ingredient-match-ui**:
   **Package settings → Danger Zone → Change visibility → Public**. Azure pulls public images
   without a password, and the images contain only public code and data.
4. Optional but recommended: **Settings → Branches → Add branch ruleset** for `main`,
   require a pull request and the status checks **test** and **terraform**.
5. Practise the PR flow:

```powershell
git switch -c docs/first-pr
Add-Content README.md "`n<!-- CI practice -->"
git commit -am "Practise pull request checks"
git push -u origin docs/first-pr
```

Open the pull request on GitHub and watch the checks.

**Expect:**
- CI: jobs **test** and **terraform** green. In the test log: `All checks passed!`, `23 passed`,
  `jq` prints `true`, `API image bytes: <number>`, `UI image bytes: <number>`.
- Deploy (after a push to main): job **publish** green, job **deploy** skipped (grey) because
  `DEPLOY_ENABLED` is not set yet. Summary lists two image names ending with the commit SHA.
- Pull request: CI runs; Deploy does not.

Write down the full commit SHA of a green Deploy run (`git rev-parse HEAD` or the run summary).
You need it in Stage 6.

**If it fails**
1. Deploy did not start: it triggers only from a successful CI run of a **push to main**; check CI.
2. `denied: permission_denied` when pushing to GHCR: **Settings → Actions → General →
   Workflow permissions** must allow read and write, or the package exists with different
   access; open the package settings and add the repository under "Manage Actions access".
3. `terraform validate` fails: read the exact file and line in the log; run
   `terraform -chdir=infra/terraform init -backend=false` and `validate` locally to reproduce.

---

## Stage 6: Azure infrastructure and first deployment

Use your **personal** Azure account and subscription. These steps create billable resources.

### 6.1 Sign in

```powershell
az login
az account list --query "[].{name:name, id:id, isDefault:isDefault}" --output table
az account set --subscription "<your-subscription-id>"
$SubscriptionId = az account show --query id --output tsv
az account show --query "{name:name, id:id, tenant:tenantId, user:user.name}" --output table
```

**Expect:** a browser sign-in, then a table showing your personal subscription and email.

### 6.2 Remote state storage (once)

```powershell
$StateAccount = "imtfstate" + (Get-Random -Minimum 10000 -Maximum 99999)
$StateAccount | Set-Content .state-account.txt
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply -var "subscription_id=$SubscriptionId" -var "storage_account_name=$StateAccount"
```

Type `yes` when asked.

**Expect:** `Terraform has been successfully initialized!`, `Plan: 3 to add, 0 to change, 0 to destroy.`,
then `Apply complete! Resources: 3 added, 0 changed, 0 destroyed.` and three backend outputs.
Keep `infra/bootstrap/terraform.tfstate` and `.state-account.txt` (both Git-ignored) somewhere safe.

### 6.3 Application infrastructure

```powershell
Copy-Item infra/terraform/terraform.tfvars.example infra/terraform/terraform.tfvars
notepad infra/terraform/terraform.tfvars
```

Set `subscription_id`, replace both `REPLACE_WITH_FULL_GIT_SHA` with the SHA from Stage 5, and set
`monthly_budget` in your billing currency. Save and close. Confirm both GHCR packages are **public**.

```powershell
$StateAccount = Get-Content .state-account.txt
terraform -chdir=infra/terraform init `
  -backend-config="resource_group_name=rg-ingredient-match-tfstate" `
  -backend-config="storage_account_name=$StateAccount" `
  -backend-config="container_name=tfstate" `
  -backend-config="key=ingredient-match.tfstate" `
  -backend-config="subscription_id=$SubscriptionId"
terraform -chdir=infra/terraform plan -out main.tfplan
terraform -chdir=infra/terraform apply main.tfplan
terraform -chdir=infra/terraform output
```

**Expect:** `Successfully configured the backend "azurerm"!`, then
`Plan: 14 to add, 0 to change, 0 to destroy.` (13 if `create_budget = false`). Apply takes about
5-10 minutes (the Container Apps environment is the slowest), then `Apply complete! Resources: 14 added`.
Outputs include `api_url`, `ui_url`, `azure_client_id`, `azure_tenant_id`, `azure_subscription_id`,
`github_oidc_subject`, and `dashboard_url`.

```powershell
$Api = terraform -chdir=infra/terraform output -raw api_url
.\scripts\smoke_test.ps1 -ApiUrl $Api
```

**Expect:** first call can take 10-60 seconds (cold start), then
`PASS: model=481eedeb61de5d41, foods=323, commit=<the SHA you used>`.

### 6.4 Connect GitHub to Azure (keyless)

In GitHub **Settings**:

1. **Environments → New environment** → `production` → Deployment branches: **Selected branches** → `main`.
2. **Secrets and variables → Actions → Secrets → New repository secret** (values from Terraform output):
   - `AZURE_CLIENT_ID` = `terraform -chdir=infra/terraform output -raw azure_client_id`
   - `AZURE_TENANT_ID` = `terraform -chdir=infra/terraform output -raw azure_tenant_id`
   - `AZURE_SUBSCRIPTION_ID` = `terraform -chdir=infra/terraform output -raw azure_subscription_id`
3. **Variables → New repository variable**: `DEPLOY_ENABLED` = `true`
   (optional: `AZURE_RESOURCE_GROUP` = `rg-ingredient-match`).

Then **Actions → Deploy → Run workflow** on `main`.

**Expect:** jobs **publish** and **deploy** green. In the Azure login step,
`subject claim - repo:bbkm8481-collab@275897558/ingredient-match-mlops@1474497430:environment:production`.
In the deploy steps: `Revision ready: ingredient-match-api--...`,
`Health OK, prediction OK, serving commit <sha>`, then the UI `Health OK: ok`.
From now on every merge to `main` deploys automatically.

### 6.5 Rollback drill (do it once; it is great interview material)

1. Note an older deployed SHA (Stage 5) and the current one.
2. **Actions → Rollback → Run workflow**: component `api`, commit_sha = older SHA.
3. **Expect:** `serving commit <older sha>`. Check `.\scripts\smoke_test.ps1 -ApiUrl $Api`.
4. Run **Deploy** again to return to the latest commit. Time the drill for your results page.

**If it fails**
1. `AADSTS700213 ... No matching federated identity record`: compare the `subject claim` in the
   log with `terraform output github_oidc_subject`. If GitHub prints the name-only form, set
   `github_subject_format = "name"` in `terraform.tfvars` and run `terraform apply` again.
2. Container app revision fails with image pull `UNAUTHORIZED`/`denied`: the GHCR package is still
   private. Make it public (Stage 5, step 3) and run `terraform apply` again.
3. `PrincipalNotFound` on the role assignment or a 403 on the budget: identity replication can lag a
   minute; re-run `terraform apply`. If the budget keeps failing, your subscription type may not support
   budgets: set `create_budget = false` and create one in **Cost Management → Budgets**.

---

## Stage 7: the UI

Local: Stage 4 already runs it at <http://localhost:8501>. Without Docker:

```powershell
$env:API_URL = "http://localhost:8000"
.\.venv\Scripts\python.exe -m streamlit run ui\app.py
```

Cloud: open `terraform -chdir=infra/terraform output -raw ui_url`.

**Expect:** title IngredientMatch, a search form, the matched USDA food, expandable alternatives
with a nutrient table (source, candidate, delta), a contribution bar chart, and a USDA link.

**If it fails**
1. "Cannot reach the API": the API is stopped or `API_URL` is wrong.
2. First search slow: cold start of both apps; the next searches are fast.
3. Empty fiber/sodium cells: intentional; USDA does not report them for every food.

---

## Stage 8: monitoring, load test, drift

```powershell
Start-Process (terraform -chdir=infra/terraform output -raw dashboard_url)
1..20 | ForEach-Object { .\scripts\smoke_test.ps1 -ApiUrl $Api | Select-Object -Last 1 }
```

**Expect:** the Azure dashboard shows request counts by status class, average response time, and
replicas (1 while busy, back to 0 a few minutes after traffic stops). Metrics appear after 1-3 minutes.
**Monitor → Alerts → Alert rules** lists three rules; the action group emails you.

Local Prometheus + Grafana:

```powershell
docker compose --profile monitoring up -d
Start-Process http://localhost:3000/d/ingredient-match
```

Load test (local Docker API, records p99):

```powershell
New-Item -ItemType Directory -Force reports | Out-Null
Get-Content scripts\load_test.js -Raw | docker run --rm -i -e "API_URL=http://host.docker.internal:8000" -v "${PWD}\reports:/results" grafana/k6:0.57.0 run --summary-export=/results/k6-local.json -
```

**Expect:** a k6 summary with `http_req_duration` p(95)/p(99) and thresholds marked as passed.
Repeat with `API_URL=$Api` for the cloud. Copy the numbers to `docs/portfolio-results.md`.

Drift check (identical data, so no drift expected):

```powershell
.\.venv\Scripts\python.exe -m ingredient_match.monitoring.drift --reference data\processed\ingredients.json --current data\processed\ingredients.json
```

**Expect:** JSON ending with `"same_dataset": true` and `"drift_detected": false`.

**If it fails**
1. Dashboard tiles say "no data": wait a few minutes after traffic; if a tile errors, open the app's
   **Metrics** blade and pin the chart manually (same metrics).
2. Grafana panels empty: send traffic first; Prometheus scrapes every 15 seconds.
3. k6 cannot connect: on Docker Desktop use `host.docker.internal`, not `localhost`.

---

## Stage 9: README and evidence

Fill `docs/portfolio-results.md` with measured values and links (CI run, image sizes, k6 p99,
cold start, rollback time, monthly cost). Replace the "pending" links at the top of `README.md`.
Add screenshots (UI, Azure dashboard, Grafana) under `docs/images/` and link them.

```powershell
git switch main; git pull
git switch -c docs/results
git add README.md docs
git commit -m "Add verified results and live links"
git push -u origin docs/results
```

Open a PR, let CI pass, merge.

---

## Stage 10: portfolio page (GitHub Pages)

1. **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. **Settings → Secrets and variables → Actions → Variables**: `PAGES_ENABLED` = `true`.
3. Edit `portfolio/index.html`: replace the "pending" status with your live links. Commit via a PR.
4. After merge, **Actions → Portfolio Pages** runs (or run it manually).

**Expect:** <https://bbkm8481-collab.github.io/ingredient-match-mlops/> shows your page.

---

## Publishing the first commit

Run this only from a machine where you are allowed to sign in to your personal GitHub account.

```powershell
git config --local user.name "Your Name"
git config --local user.email "bbkm8481@gmail.com"
git add .
git status --short
git commit -m "Build IngredientMatch MLOps portfolio"
git branch -M main
git push -u origin main
```

**Expect:** `git status --short` lists only source files (no `.venv`, `data`, `artifacts`, `mlruns`,
`*.tfstate`, or `terraform.tfvars`). The push opens a browser sign-in for GitHub the first time.
`git push` ends with `branch 'main' set up to track 'origin/main'`.
