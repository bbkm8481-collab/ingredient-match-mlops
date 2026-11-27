output "api_url" {
  value = "https://${azurerm_container_app.api.ingress[0].fqdn}"
}

output "ui_url" {
  value = "https://${azurerm_container_app.ui.ingress[0].fqdn}"
}

output "resource_group_name" {
  value = azurerm_resource_group.app.name
}

# Copy these three values into GitHub Actions secrets (they are identifiers, not passwords).
output "azure_client_id" {
  value = azurerm_user_assigned_identity.github.client_id
}

output "azure_tenant_id" {
  value = data.azurerm_client_config.current.tenant_id
}

output "azure_subscription_id" {
  value = data.azurerm_subscription.current.subscription_id
}

output "github_oidc_subject" {
  value = local.github_subject
}

output "dashboard_url" {
  value = "https://portal.azure.com/#@${data.azurerm_client_config.current.tenant_id}/dashboard/arm${azurerm_portal_dashboard.main.id}"
}
