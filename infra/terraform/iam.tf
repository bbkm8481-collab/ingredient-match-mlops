locals {
  github_subject_immutable = "repo:${var.github_owner}@${var.github_owner_id}/${var.github_repository}@${var.github_repository_id}:environment:${var.github_environment}"
  github_subject_name      = "repo:${var.github_owner}/${var.github_repository}:environment:${var.github_environment}"
  github_subject           = var.github_subject_format == "immutable" ? local.github_subject_immutable : local.github_subject_name
}

# Keyless deployment: GitHub's short-lived OIDC token is exchanged for this identity.
resource "azurerm_user_assigned_identity" "github" {
  name                = "id-ingredient-match-github"
  location            = azurerm_resource_group.app.location
  resource_group_name = azurerm_resource_group.app.name
  tags                = local.tags
}

resource "azurerm_federated_identity_credential" "github" {
  name                      = "github-${var.github_environment}"
  user_assigned_identity_id = azurerm_user_assigned_identity.github.id
  audience                  = ["api://AzureADTokenExchange"]
  issuer                    = "https://token.actions.githubusercontent.com"
  subject                   = local.github_subject
}

# Scoped to this application's resource group only, not the subscription or state storage.
resource "azurerm_role_assignment" "github_deploy" {
  scope                = azurerm_resource_group.app.id
  role_definition_name = "Contributor"
  principal_id         = azurerm_user_assigned_identity.github.principal_id
  principal_type       = "ServicePrincipal"
}
