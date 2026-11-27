resource "azurerm_monitor_action_group" "owner" {
  name                = "ag-ingredient-match"
  resource_group_name = azurerm_resource_group.app.name
  short_name          = "ingmatch"
  tags                = local.tags

  email_receiver {
    name                    = "owner"
    email_address           = var.notification_email
    use_common_alert_schema = true
  }
}

locals {
  monitored_apps = {
    api = azurerm_container_app.api.id
    ui  = azurerm_container_app.ui.id
  }
}

# Platform metrics are collected by Azure for every replica, including after scale-to-zero.
resource "azurerm_monitor_metric_alert" "server_errors" {
  for_each            = local.monitored_apps
  name                = "alert-ingredient-match-${each.key}-5xx"
  resource_group_name = azurerm_resource_group.app.name
  scopes              = [each.value]
  description         = "More than 5 HTTP 5xx responses in a 5-minute window."
  severity            = 2
  frequency           = "PT1M"
  window_size         = "PT5M"
  tags                = local.tags

  criteria {
    metric_namespace = "Microsoft.App/containerapps"
    metric_name      = "Requests"
    aggregation      = "Total"
    operator         = "GreaterThan"
    threshold        = 5

    dimension {
      name     = "statusCodeCategory"
      operator = "Include"
      values   = ["5xx"]
    }
  }

  action {
    action_group_id = azurerm_monitor_action_group.owner.id
  }
}

resource "azurerm_monitor_metric_alert" "api_latency" {
  name                = "alert-ingredient-match-api-latency"
  resource_group_name = azurerm_resource_group.app.name
  scopes              = [azurerm_container_app.api.id]
  description         = "Average API response time above 2000 ms over 15 minutes."
  severity            = 3
  frequency           = "PT5M"
  window_size         = "PT15M"
  tags                = local.tags

  criteria {
    metric_namespace = "Microsoft.App/containerapps"
    metric_name      = "ResponseTime"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 2000
  }

  action {
    action_group_id = azurerm_monitor_action_group.owner.id
  }
}

resource "azurerm_portal_dashboard" "main" {
  name                = "dash-ingredient-match"
  resource_group_name = azurerm_resource_group.app.name
  location            = azurerm_resource_group.app.location
  tags                = merge(local.tags, { "hidden-title" = "IngredientMatch production" })

  dashboard_properties = templatefile("${path.module}/dashboard.json.tftpl", {
    api_id  = azurerm_container_app.api.id
    ui_id   = azurerm_container_app.ui.id
    api_url = "https://${azurerm_container_app.api.ingress[0].fqdn}"
    ui_url  = "https://${azurerm_container_app.ui.ingress[0].fqdn}"
  })
}
