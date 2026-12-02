terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
    google = {
      source  = "hashicorp/google"
      version = "~> 5.40"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
}

variable "aws_region" {
  type    = string
  default = "ap-southeast-2"
}

variable "gcp_project_id" {
  type    = string
  default = "spendshield-dev-project"
}

variable "gcp_region" {
  type    = string
  default = "us-central1"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "enable_kms" {
  type    = bool
  default = false
}

variable "enable_pitr" {
  type    = bool
  default = false
}

variable "daily_budget_usd" {
  type    = number
  default = 0.01
}

variable "alert_email" {
  type    = string
  default = ""
}

variable "internal_auth_token" {
  type      = string
  sensitive = true
  default   = ""
}

variable "lambda_zip_path" {
  type    = string
  default = ""
}

locals {
  resolved_lambda_zip = var.lambda_zip_path != "" ? var.lambda_zip_path : "${path.module}/../../../build/worker-aws.zip"
}

variable "worker_gcp_image" {
  type    = string
  default = ""
}

variable "quarantine_pool_image" {
  type    = string
  default = ""
}

module "shared" {
  source = "../../shared"

  environment                = var.environment
  daily_budget_usd_per_cloud = var.daily_budget_usd
}

module "aws" {
  source = "../../aws"

  aws_region          = var.aws_region
  environment         = var.environment
  daily_budget_usd    = var.daily_budget_usd
  alert_email         = var.alert_email
  enable_kms          = var.enable_kms
  enable_pitr         = var.enable_pitr
  internal_auth_token = var.internal_auth_token
  lambda_zip_path     = local.resolved_lambda_zip
}

module "gcp" {
  source = "../../gcp"

  gcp_project_id        = var.gcp_project_id
  gcp_region            = var.gcp_region
  environment           = var.environment
  enable_kms            = var.enable_kms
  internal_auth_token   = var.internal_auth_token
  worker_gcp_image      = var.worker_gcp_image
  quarantine_pool_image = var.quarantine_pool_image
}

output "aws_worker_url" {
  value = module.aws.worker_aws_url
}

output "aws_worker_function_name" {
  value = module.aws.worker_aws_function_name
}

output "aws_decision_log_bucket" {
  value = module.aws.decision_log_bucket
}

output "aws_traffic_features_table" {
  value = module.aws.traffic_features_table
}

output "aws_tenants_table" {
  value = module.aws.tenants_table
}

output "aws_telemetry_queue_url" {
  value = module.aws.telemetry_queue_url
}

output "gcp_worker_url" {
  value = module.gcp.worker_gcp_service_url
}

output "gcp_worker_service_name" {
  value = module.gcp.worker_gcp_service_name
}

output "gcp_quarantine_url" {
  value = module.gcp.quarantine_service_url
}

output "gcp_quarantine_service_name" {
  value = module.gcp.quarantine_service_name
}

output "gcp_artifact_registry_repo" {
  value = module.gcp.artifact_registry_repo
}

output "gcp_decision_log_bucket" {
  value = module.gcp.decision_log_bucket
}

output "gcp_pubsub_topic_name" {
  value = module.gcp.pubsub_topic_name
}
