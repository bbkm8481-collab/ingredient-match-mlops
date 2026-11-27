#!/usr/bin/env bash
# Deploy one image to one Azure Container App, prove the new revision is serving,
# and restore the previous image automatically if verification fails.
# Usage: deploy_azure.sh <container-app-name> <image> <health-path> [expected-git-commit]
set -euo pipefail

app="$1"
image="$2"
health_path="$3"
expected_commit="${4:-}"
: "${RESOURCE_GROUP:?Set RESOURCE_GROUP}"

az config set extension.use_dynamic_install=yes_without_prompt --only-show-errors > /dev/null

show() {
  az containerapp show --name "$app" --resource-group "$RESOURCE_GROUP" --query "$1" --output tsv
}

wait_for_ready_revision() {
  local latest="" ready="" revision_fqdn=""
  for _ in $(seq 1 40); do
    latest=$(show properties.latestRevisionName || true)
    ready=$(show properties.latestReadyRevisionName || true)
    if [[ -n "$latest" && "$latest" == "$ready" ]]; then
      echo "Revision ready: $latest"
      return 0
    fi
    # A request to the revision-specific URL wakes a revision that is scaled to zero.
    revision_fqdn=$(show properties.latestRevisionFqdn || true)
    if [[ -n "$revision_fqdn" ]]; then
      curl --silent --output /dev/null --max-time 30 "https://${revision_fqdn}${health_path}" || true
    fi
    echo "Waiting for revision ${latest:-unknown} (ready: ${ready:-none})"
    sleep 15
  done
  echo "Revision ${latest:-unknown} did not become ready" >&2
  return 1
}

verify() {
  local body="" actual=""
  wait_for_ready_revision || return 1
  for _ in $(seq 1 10); do
    if body=$(curl --fail --silent --show-error --max-time 120 "https://${fqdn}${health_path}"); then
      if [[ -z "$expected_commit" ]]; then
        echo "Health OK: $body"
        return 0
      fi
      actual=$(jq -r '.git_commit // empty' <<< "$body" || true)
      if [[ "$actual" == "$expected_commit" ]]; then
        curl --fail --silent --show-error --max-time 120 \
          -H 'Content-Type: application/json' \
          -d '{"ingredient":"apple","top_k":3}' "https://${fqdn}/similar" > /dev/null || return 1
        echo "Health OK, prediction OK, serving commit $actual"
        return 0
      fi
      echo "Still serving commit ${actual:-unknown}; expected $expected_commit"
    fi
    sleep 15
  done
  return 1
}

previous_image=$(show "properties.template.containers[0].image")
fqdn=$(show properties.configuration.ingress.fqdn)
echo "App:           $app"
echo "Current image: $previous_image"
echo "Target image:  $image"

if az containerapp update --name "$app" --resource-group "$RESOURCE_GROUP" --image "$image" --output none && verify; then
  status="deployed"
else
  echo "::error::$app failed verification; restoring $previous_image"
  az containerapp update --name "$app" --resource-group "$RESOURCE_GROUP" --image "$previous_image" --output none
  expected_commit=""
  verify || echo "::error::Previous image restored but still unhealthy; investigate immediately"
  status="rolled back"
fi

{
  echo "### $app: $status"
  echo "- URL: https://$fqdn"
  echo "- Target image: \`$image\`"
  echo "- Previous image (manual rollback target): \`$previous_image\`"
} >> "${GITHUB_STEP_SUMMARY:-/dev/null}"

[[ "$status" == "deployed" ]]
