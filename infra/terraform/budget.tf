# Budget alerts notify only. They never stop resources or cap spending.
resource "azurerm_consumption_budget_subscription" "monthly" {
  count           = var.create_budget ? 1 : 0
  name            = "budget-ingredient-match-monthly"
  subscription_id = data.azurerm_subscription.current.id
  amount          = var.monthly_budget
  time_grain      = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01'T'00:00:00'Z'", timestamp())
  }

  notification {
    enabled        = true
    threshold      = 50
    operator       = "GreaterThan"
    threshold_type = "Actual"
    contact_emails = [var.notification_email]
  }

  notification {
    enabled        = true
    threshold      = 90
    operator       = "GreaterThan"
    threshold_type = "Actual"
    contact_emails = [var.notification_email]
  }

  notification {
    enabled        = true
    threshold      = 100
    operator       = "GreaterThan"
    threshold_type = "Forecasted"
    contact_emails = [var.notification_email]
  }

  # timestamp() changes on every plan; the start month is fixed after creation.
  lifecycle {
    ignore_changes = [time_period]
  }
}
