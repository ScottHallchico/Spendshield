terraform {
  required_version = ">= 1.6.0"
}

variable "project_name" {
  type    = string
  default = "spendshield"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "daily_budget_usd_per_cloud" {
  type    = number
  default = 2.00
}

variable "quarantine_max_concurrency" {
  type    = number
  default = 5
}

variable "github_repo" {
  type        = string
  description = "GitHub org/repo for OIDC federation (e.g. owner/spendshield)"
  default     = "example-org/spendshield"
}

locals {
  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

output "common_tags" {
  value = local.common_tags
}

output "budget_guardrail_usd" {
  value = var.daily_budget_usd_per_cloud
}
