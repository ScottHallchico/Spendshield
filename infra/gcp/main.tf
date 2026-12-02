terraform {
  required_version = ">= 1.6.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.40"
    }
  }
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

variable "quarantine_max_instances" {
  type    = number
  default = 5
}

variable "worker_max_instances" {
  type    = number
  default = 5
}

variable "enable_kms" {
  type        = bool
  description = "Set true to provision Cloud KMS asymmetric signing keys. False avoids monthly key-version fees."
  default     = false
}

variable "internal_auth_token" {
  type      = string
  sensitive = true
  default   = ""
}

variable "worker_gcp_image" {
  type    = string
  default = ""
}

variable "quarantine_pool_image" {
  type    = string
  default = ""
}

variable "github_repo" {
  type    = string
  default = "example-org/spendshield"
}

locals {
  base_apis = [
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "pubsub.googleapis.com",
    "monitoring.googleapis.com",
    "cloudbuild.googleapis.com",
  ]
  enabled_apis = var.enable_kms ? concat(local.base_apis, ["cloudkms.googleapis.com"]) : local.base_apis
}

# 0. Enable required GCP APIs
resource "google_project_service" "apis" {
  for_each           = toset(local.enabled_apis)
  project            = var.gcp_project_id
  service            = each.value
  disable_on_destroy = false
}

# 1. Artifact Registry for Cloud Run container images
resource "google_artifact_registry_repository" "spendshield" {
  project       = var.gcp_project_id
  location      = var.gcp_region
  repository_id = "spendshield-${var.environment}"
  description   = "SpendShield container images"
  format        = "DOCKER"

  depends_on = [google_project_service.apis]
}

# 2. Optional KMS Keyring & Asymmetric Signing Key for Decision Log
resource "google_kms_key_ring" "spendshield" {
  count    = var.enable_kms ? 1 : 0
  project  = var.gcp_project_id
  name     = "spendshield-keyring-${var.environment}"
  location = var.gcp_region

  depends_on = [google_project_service.apis]
}

resource "google_kms_crypto_key" "decision_signer" {
  count           = var.enable_kms ? 1 : 0
  name            = "decision-log-signer"
  key_ring        = google_kms_key_ring.spendshield[0].id
  purpose         = "ASYMMETRIC_SIGN"
  rotation_period = "7776000s"

  version_template {
    algorithm = "EC_SIGN_P256_SHA256"
  }
}

# 3. GCS Bucket for Signed Decision Log / Cross-Cloud Witness Anchors (us-central1 Always Free eligible)
resource "google_storage_bucket" "decision_log" {
  project                     = var.gcp_project_id
  name                        = "spendshield-decision-log-${var.gcp_project_id}-${var.environment}"
  location                    = var.gcp_region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = var.environment == "dev"

  versioning {
    enabled = true
  }
}

# 4. Pub/Sub Topic for Feature Telemetry
resource "google_pubsub_topic" "telemetry" {
  project    = var.gcp_project_id
  name       = "spendshield-telemetry-${var.environment}"
  depends_on = [google_project_service.apis]
}

# 5. Least-Privilege Service Accounts
resource "google_service_account" "quarantine_runner" {
  project      = var.gcp_project_id
  account_id   = "quarantine-runner-${var.environment}"
  display_name = "SpendShield Quarantine Pool Least-Privilege SA"
}

resource "google_service_account" "worker_gcp_runner" {
  project      = var.gcp_project_id
  account_id   = "worker-gcp-runner-${var.environment}"
  display_name = "SpendShield GCP Worker Least-Privilege SA"
}

# 6. Cloud Run Quarantine Pool (Hard-Capped max_instance_count=5 to prevent EDoS blowup)
resource "google_cloud_run_v2_service" "quarantine_pool" {
  project  = var.gcp_project_id
  name     = "spendshield-quarantine-pool-${var.environment}"
  location = var.gcp_region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.quarantine_runner.email

    scaling {
      min_instance_count = 0
      max_instance_count = var.quarantine_max_instances
    }

    containers {
      image = var.quarantine_pool_image != "" ? var.quarantine_pool_image : "us-docker.pkg.dev/cloudrun/container/hello"
      env {
        name  = "QUARANTINE_MAX_CONCURRENCY"
        value = "5"
      }
      env {
        name  = "SPENDSHIELD_INTERNAL_TOKEN"
        value = var.internal_auth_token
      }
      resources {
        cpu_idle = true
        limits = {
          cpu    = "1"
          memory = "256Mi"
        }
      }
    }
  }

  depends_on = [google_project_service.apis]
}

# 7. Cloud Run GCP Worker
resource "google_cloud_run_v2_service" "worker_gcp" {
  project  = var.gcp_project_id
  name     = "spendshield-worker-gcp-${var.environment}"
  location = var.gcp_region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.worker_gcp_runner.email

    scaling {
      min_instance_count = 0
      max_instance_count = var.worker_max_instances
    }

    containers {
      image = var.worker_gcp_image != "" ? var.worker_gcp_image : "us-docker.pkg.dev/cloudrun/container/hello"
      env {
        name  = "GCP_REGION"
        value = var.gcp_region
      }
      env {
        name  = "SPENDSHIELD_INTERNAL_TOKEN"
        value = var.internal_auth_token
      }
      resources {
        cpu_idle = true
        limits = {
          cpu    = "1"
          memory = "256Mi"
        }
      }
    }
  }

  depends_on = [google_project_service.apis]
}

# Allow HTTPS invocation (app enforces x-internal-auth header)
resource "google_cloud_run_v2_service_iam_member" "quarantine_public" {
  project  = var.gcp_project_id
  location = var.gcp_region
  name     = google_cloud_run_v2_service.quarantine_pool.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

resource "google_cloud_run_v2_service_iam_member" "worker_gcp_public" {
  project  = var.gcp_project_id
  location = var.gcp_region
  name     = google_cloud_run_v2_service.worker_gcp.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# 8. Workload Identity Pool for GitHub Actions / Cross-Cloud OIDC (no static JSON keys)
resource "google_iam_workload_identity_pool" "github" {
  project                   = var.gcp_project_id
  workload_identity_pool_id = "spendshield-github-${var.environment}"
  display_name              = "GitHub Actions OIDC Pool"
}

output "quarantine_service_url" {
  value = google_cloud_run_v2_service.quarantine_pool.uri
}

output "quarantine_service_name" {
  value = google_cloud_run_v2_service.quarantine_pool.name
}

output "worker_gcp_service_url" {
  value = google_cloud_run_v2_service.worker_gcp.uri
}

output "worker_gcp_service_name" {
  value = google_cloud_run_v2_service.worker_gcp.name
}

output "artifact_registry_repo" {
  value = "${var.gcp_region}-docker.pkg.dev/${var.gcp_project_id}/${google_artifact_registry_repository.spendshield.repository_id}"
}

output "decision_log_bucket" {
  value = google_storage_bucket.decision_log.name
}

output "pubsub_topic_name" {
  value = google_pubsub_topic.telemetry.name
}
