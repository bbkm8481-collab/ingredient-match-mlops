variable "subscription_id" {
  type        = string
  description = "Personal Azure subscription ID (GUID)."
}

variable "location" {
  type    = string
  default = "centralindia"
}

variable "resource_group_name" {
  type    = string
  default = "rg-ingredient-match"
}

variable "notification_email" {
  type        = string
  description = "Receives budget and alert emails."
}

variable "monthly_budget" {
  type        = number
  description = "Whole number in the subscription billing currency (for example 5 USD or 500 INR)."

  validation {
    condition     = var.monthly_budget > 0 && floor(var.monthly_budget) == var.monthly_budget
    error_message = "Use a positive whole number."
  }
}

variable "create_budget" {
  type        = bool
  default     = true
  description = "Set false only if your subscription type does not support Cost Management budgets."
}

variable "api_image" {
  type        = string
  description = "Initial public GHCR API image. Later images are deployed by GitHub Actions."

  validation {
    condition     = can(regex("^ghcr\\.io/[a-z0-9._/-]+(:[A-Za-z0-9._-]+|@sha256:[a-f0-9]{64})$", var.api_image))
    error_message = "Use ghcr.io/<owner>/ingredient-match-api:<full-git-sha> or an @sha256 digest."
  }
}

variable "ui_image" {
  type        = string
  description = "Initial public GHCR UI image. Later images are deployed by GitHub Actions."

  validation {
    condition     = can(regex("^ghcr\\.io/[a-z0-9._/-]+(:[A-Za-z0-9._-]+|@sha256:[a-f0-9]{64})$", var.ui_image))
    error_message = "Use ghcr.io/<owner>/ingredient-match-ui:<full-git-sha> or an @sha256 digest."
  }
}

# Public GitHub identifiers (not secrets). Repositories created after 2026-07-15 use
# immutable OIDC subjects that include these numeric IDs.
variable "github_owner" {
  type    = string
  default = "bbkm8481-collab"
}

variable "github_owner_id" {
  type    = string
  default = "275897558"
}

variable "github_repository" {
  type    = string
  default = "ingredient-match-mlops"
}

variable "github_repository_id" {
  type    = string
  default = "1474497430"
}

variable "github_environment" {
  type    = string
  default = "production"
}

variable "github_subject_format" {
  type        = string
  default     = "immutable"
  description = "Must match the 'subject claim' printed by azure/login: immutable or name."

  validation {
    condition     = contains(["immutable", "name"], var.github_subject_format)
    error_message = "Use immutable or name."
  }
}
