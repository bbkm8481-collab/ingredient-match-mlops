# Azure deployment reference

The step-by-step commands are in [stages.md](stages.md#stage-6-azure-infrastructure-and-first-deployment).
This page explains **what** gets created, **who** can do what, and how to troubleshoot.

## What Terraform creates

| Folder | Resource | Purpose | Cost notes |
|---|---|---|---|
| `infra/bootstrap` | Resource group `rg-ingredient-match-tfstate` | Holds state storage | Free |
| | Storage account (LRS, TLS 1.2, versioning, 7-day soft delete) + private container `tfstate` | Remote Terraform state with locking | Cents per month |
| `infra/terraform` | Resource group `rg-ingredient-match` | All app resources; deploy identity is scoped here | Free |
| | Log Analytics workspace (30 days, 0.5 GB/day cap) | Container logs | Free allowance, then per GB |
| | Container Apps environment (consumption) | Shared network/logging boundary for the apps | No charge by itself |
| | Container Apps `ingredient-match-api`, `ingredient-match-ui` | Serving, HTTPS, scale 0-2 / 0-1 | Free monthly grant, then per vCPU-s/GiB-s/request |
| | User-assigned identity + federated credential + role assignment | Keyless GitHub deployment | Free |
| | Action group, 3 metric alert rules | Email on 5xx and slow responses | Small per-rule monthly charge |
| | Portal dashboard | Requests, response time, replicas | Free |
| | Subscription budget | Cost emails (never stops spending) | Free |

Images live in **GitHub Container Registry** (public), not Azure Container Registry, to avoid a
monthly registry fee and stored registry passwords.

## Who can do what

| Identity | Permissions | Used for |
|---|---|---|
| You (Azure CLI login) | Subscription Owner on your personal subscription | Bootstrap, Terraform apply, budgets |
| GitHub `deploy`/`rollback` jobs | Federated credential → managed identity → `Contributor` on `rg-ingredient-match` only | `az containerapp update/show` |
| GitHub `publish` job | `GITHUB_TOKEN` with `packages: write` | Push images to GHCR |
| Container Apps | Anonymous pull of public GHCR images | Run containers |

The federated credential trusts only tokens whose subject is exactly
`repo:bbkm8481-collab@275897558/ingredient-match-mlops@1474497430:environment:production`
(GitHub's immutable subject format for repositories created after 2026-07-15). Pull requests,
other branches, forks, and renamed or recreated repositories cannot obtain Azure access.

## GitHub settings checklist

| Where | Name | Value |
|---|---|---|
| Environments | `production` | Deployment branches: `main` only (add yourself as required reviewer for manual approval) |
| Secrets | `AZURE_CLIENT_ID` | `terraform output -raw azure_client_id` |
| Secrets | `AZURE_TENANT_ID` | `terraform output -raw azure_tenant_id` |
| Secrets | `AZURE_SUBSCRIPTION_ID` | `terraform output -raw azure_subscription_id` |
| Variables | `DEPLOY_ENABLED` | `true` after the first successful Terraform apply |
| Variables | `AZURE_RESOURCE_GROUP` | Optional; defaults to `rg-ingredient-match` |
| Variables | `PAGES_ENABLED` | `true` to publish the portfolio page |
| Variables | `DRIFT_ENABLED`, `CANDIDATE_DATA_CONFIG` | Optional drift workflow (see operations.md) |
| Packages | `ingredient-match-api`, `ingredient-match-ui` | Visibility **Public** |

The three Azure IDs are identifiers, not passwords; storing them as secrets keeps them out of logs.

## How a release flows

1. Merge to `main` → **CI** passes → **Deploy** starts (`workflow_run`).
2. `publish` builds and pushes `ingredient-match-api:<sha>` and `ingredient-match-ui:<sha>`.
3. `deploy` logs in with OIDC and runs `scripts/deploy_azure.sh` for the API, then the UI:
   remember current image → `az containerapp update --image <digest>` → wait until
   `latestReadyRevisionName == latestRevisionName` → check `/health` (API: `git_commit` must equal
   the SHA, then a real `/similar` call) → success, or restore the previous image and fail the job.
4. The run summary lists URLs, the new image, and the previous image for manual rollback.

The API and UI are released one after the other, not atomically. Keep API changes backward
compatible with the currently deployed UI.

## Rollback options

1. **Automatic**: built into every deployment (step 3 above).
2. **Workflow**: Actions → Rollback → component + known-good commit SHA.
3. **Emergency CLI** (personal laptop):

```powershell
az containerapp show -n ingredient-match-api -g rg-ingredient-match --query "properties.template.containers[0].image" -o tsv
az containerapp update -n ingredient-match-api -g rg-ingredient-match --image ghcr.io/bbkm8481-collab/ingredient-match-api:<known-good-sha>
az containerapp revision list -n ingredient-match-api -g rg-ingredient-match --query "[].{name:name, active:properties.active, created:properties.createdTime}" -o table
```

After any rollback, also revert or fix the code on `main`, or the next merge redeploys the problem.

## Terraform and CI ownership

Terraform creates the apps with an initial image. After that, CI changes the image, so Terraform
ignores `template[0].container[0].image`. Other template changes in Terraform (CPU, probes,
environment variables) create a new revision when applied; read every plan before applying.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `AADSTS700213` / `AADSTS7002138` in Azure login | Subject mismatch (format or case) | Compare log `subject claim` with `terraform output github_oidc_subject`; set `github_subject_format = "name"` if GitHub uses name-based subjects; re-apply |
| `AuthorizationFailed` in deploy | Role assignment missing/propagating, or wrong resource group | Wait a few minutes; check `AZURE_RESOURCE_GROUP`; `az role assignment list --assignee <client-id> -o table` |
| Revision stuck / `ImagePullBackOff` / `UNAUTHORIZED` | GHCR package private or wrong tag | Make the package public; check the exact tag in GitHub Packages |
| Revision fails startup probe | App crashes or model missing | `az containerapp logs show -n ingredient-match-api -g rg-ingredient-match --type console --tail 100` |
| `MissingSubscriptionRegistration` | Resource provider not registered | Re-run `terraform apply` (it registers providers) or `az provider register -n Microsoft.App --wait` |
| Budget creation 403/400 | Subscription type does not support budgets or missing Cost Management rights | `create_budget = false`, create the budget in the portal |
| `Error acquiring the state lock` | A previous run crashed | Make sure no other run is active, then `terraform force-unlock <lock-id>` |
| Storage account name taken | Names are global | Choose another `imtfstate<digits>` |
