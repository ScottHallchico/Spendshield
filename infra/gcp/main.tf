terraform {
  required_version = ">= 1.6.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.40"
    }
  }
}

provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
}

variable "gcp_project_id" {
  type    = string
  default = "spendshield-dev-project"
}

variable "gcp_region" {
  type    = string
  default = "asia-south1"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "quarantine_max_instances" {
  type    = number
  default = 5
}

variable "github_repo" {
  type    = string
  default = "example-org/spendshield"
}

# 1. KMS Keyring & Asymmetric Signing Key for Decision Log
resource "google_kms_key_ring" "spendshield" {
  name     = "spendshield-keyring-${var.environment}"
  location = var.gcp_region
}

resource "google_kms_crypto_key" "decision_signer" {
  name            = "decision-log-signer"
  key_ring        = google_kms_key_ring.spendshield.id
  purpose         = "ASYMMETRIC_SIGN"
  rotation_period = "7776000s"

  version_template {
    algorithm = "EC_SIGN_P256_SHA256"
  }
}

# 2. GCS Bucket for Signed Decision Log / Cross-Cloud Witness Anchors
resource "google_storage_bucket" "decision_log" {
  name                        = "spendshield-decision-log-${var.gcp_project_id}-${var.environment}"
  location                    = var.gcp_region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }
}

# 3. Pub/Sub Topic for Feature Telemetry
resource "google_pubsub_topic" "telemetry" {
  name = "spendshield-telemetry-${var.environment}"
}

# 4. Cloud Run Quarantine Pool (Hard-Capped max_instance_count to prevent EDoS blowup)
resource "google_service_account" "quarantine_runner" {
  account_id   = "quarantine-runner-${var.environment}"
  display_name = "SpendShield Quarantine Pool Least-Privilege SA"
}

resource "google_cloud_run_v2_service" "quarantine_pool" {
  name     = "spendshield-quarantine-pool-${var.environment}"
  location = var.gcp_region
  ingress  = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"

  template {
    service_account = google_service_account.quarantine_runner.email

    scaling {
      min_instance_count = 0
      max_instance_count = var.quarantine_max_instances
    }

    containers {
      image = "us-docker.pkg.dev/cloudrun/container/hello"
      env {
        name  = "QUARANTINE_MAX_CONCURRENCY"
        value = "5"
      }
      resources {
        limits = {
          cpu    = "1"
          memory = "256Mi"
        }
      }
    }
  }
}

# 5. Workload Identity Pool for GitHub Actions / Cross-Cloud OIDC (no static JSON keys)
resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "spendshield-github-${var.environment}"
  display_name              = "GitHub Actions OIDC Pool"
}

output "quarantine_service_url" {
  value = google_cloud_run_v2_service.quarantine_pool.uri
}

output "decision_log_bucket" {
  value = google_storage_bucket.decision_log.name
}
