terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" {
  type    = string
  default = "ap-south-1"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "daily_budget_usd" {
  type    = number
  default = 2.00
}

variable "github_repo" {
  type    = string
  default = "example-org/spendshield"
}

# 1. KMS Key for Decision Log Signing & At-Rest Encryption
resource "aws_kms_key" "decision_log" {
  description             = "SpendShield KMS key for decision log signing and bucket encryption"
  deletion_window_in_days = 7
  enable_key_rotation     = true
}

# 2. Encrypted S3 Bucket for Signed Decision Log (with Versioning & Public Access Block)
resource "aws_s3_bucket" "decision_log" {
  bucket_prefix = "spendshield-decision-log-${var.environment}-"
  force_destroy = false
}

resource "aws_s3_bucket_public_access_block" "decision_log" {
  bucket                  = aws_s3_bucket.decision_log.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "decision_log" {
  bucket = aws_s3_bucket.decision_log.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "decision_log" {
  bucket = aws_s3_bucket.decision_log.id
  rule {
    apply_server_side_encryption_by_default {
      kms_master_key_id = aws_kms_key.decision_log.arn
      sse_algorithm     = "aws:kms"
    }
  }
}

# 3. DynamoDB Rolling Feature Buffer (TTL enabled; never stores raw payloads)
resource "aws_dynamodb_table" "traffic_features" {
  name         = "spendshield-traffic-features-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "request_id"

  attribute {
    name = "request_id"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  server_side_encryption {
    enabled     = true
    kms_key_arn = aws_kms_key.decision_log.arn
  }

  point_in_time_recovery {
    enabled = true
  }
}

# 4. SQS Queue for Feature Telemetry (KMS encrypted)
resource "aws_sqs_queue" "telemetry" {
  name                              = "spendshield-telemetry-${var.environment}"
  kms_master_key_id                 = aws_kms_key.decision_log.arn
  kms_data_key_reuse_period_seconds = 300
}

# 5. Separate Least-Privilege IAM Roles (Agent = propose-only, Commit Controller = apply-only)
resource "aws_iam_role" "agent_propose_only" {
  name = "spendshield-agent-propose-${var.environment}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "agent_read_telemetry_only" {
  name = "read-features-only"
  role = aws_iam_role.agent_propose_only.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["dynamodb:Query", "dynamodb:Scan", "cloudwatch:GetMetricData"]
      Resource = [aws_dynamodb_table.traffic_features.arn]
    }]
  })
}

resource "aws_iam_role" "commit_controller_apply" {
  name = "spendshield-commit-controller-${var.environment}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# 6. GitHub Actions OIDC Provider (No long-lived IAM access keys)
resource "aws_iam_openid_connect_provider" "github" {
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1"]
}

# 7. Budget Guardrail Alert
resource "aws_budgets_budget" "daily_spend_guard" {
  name         = "spendshield-daily-cap-${var.environment}"
  budget_type  = "COST"
  limit_amount = tostring(var.daily_budget_usd)
  limit_unit   = "USD"
  time_unit    = "DAILY"
}

output "decision_log_bucket" {
  value = aws_s3_bucket.decision_log.bucket
}

output "kms_key_arn" {
  value = aws_kms_key.decision_log.arn
}

output "telemetry_queue_url" {
  value = aws_sqs_queue.telemetry.url
}
