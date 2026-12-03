terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}

variable "aws_region" {
  type    = string
  default = "ap-southeast-2"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "daily_budget_usd" {
  type    = number
  default = 0.01
}

variable "alert_email" {
  type    = string
  default = ""
}

variable "github_repo" {
  type    = string
  default = "example-org/spendshield"
}

variable "enable_kms" {
  type        = bool
  description = "Set true to provision a customer-managed KMS key (~$1/mo). False uses free AWS-managed encryption."
  default     = false
}

variable "enable_pitr" {
  type        = bool
  description = "Enable DynamoDB point-in-time recovery (adds per-GB backup cost)."
  default     = false
}

variable "create_github_oidc" {
  type    = bool
  default = false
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
  resolved_lambda_zip = var.lambda_zip_path != "" ? var.lambda_zip_path : "${path.module}/../../build/worker-aws.zip"
}

# 1. Optional KMS Key for Decision Log Signing & At-Rest Encryption
resource "aws_kms_key" "decision_log" {
  count                   = var.enable_kms ? 1 : 0
  description             = "SpendShield KMS key for decision log signing and bucket encryption"
  deletion_window_in_days = 7
  enable_key_rotation     = true
}

# 2. Encrypted S3 Bucket for Signed Decision Log (with Versioning & Public Access Block)
resource "aws_s3_bucket" "decision_log" {
  bucket_prefix = "spendshield-decision-log-${var.environment}-"
  force_destroy = var.environment == "dev"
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
      kms_master_key_id = var.enable_kms ? aws_kms_key.decision_log[0].arn : null
      sse_algorithm     = var.enable_kms ? "aws:kms" : "AES256"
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
    kms_key_arn = var.enable_kms ? aws_kms_key.decision_log[0].arn : null
  }

  point_in_time_recovery {
    enabled = var.enable_pitr
  }
}

# 3b. DynamoDB Tenant API Keys Table (stores SHA-256 hashed API keys)
resource "aws_dynamodb_table" "tenants" {
  name         = "spendshield-tenants-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "key_hash"

  attribute {
    name = "key_hash"
    type = "S"
  }

  server_side_encryption {
    enabled     = true
    kms_key_arn = var.enable_kms ? aws_kms_key.decision_log[0].arn : null
  }
}

# 4. SQS Queue for Feature Telemetry
resource "aws_sqs_queue" "telemetry" {
  name                              = "spendshield-telemetry-${var.environment}"
  kms_master_key_id                 = var.enable_kms ? aws_kms_key.decision_log[0].arn : null
  kms_data_key_reuse_period_seconds = var.enable_kms ? 300 : null
  sqs_managed_sse_enabled           = var.enable_kms ? null : true
}

# 5. Live AWS Lambda Worker + Free Function URL
resource "aws_iam_role" "worker_aws_exec" {
  name = "spendshield-worker-aws-exec-${var.environment}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "worker_aws_basic_logs" {
  role       = aws_iam_role.worker_aws_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_lambda_function" "worker_aws" {
  function_name    = "spendshield-worker-aws-${var.environment}"
  role             = aws_iam_role.worker_aws_exec.arn
  runtime          = "nodejs22.x"
  handler          = "index.handler"
  filename         = local.resolved_lambda_zip
  source_code_hash = filebase64sha256(local.resolved_lambda_zip)
  memory_size      = 256
  timeout          = 10

  environment {
    variables = {
      SPENDSHIELD_INTERNAL_TOKEN = var.internal_auth_token
    }
  }
}

resource "aws_lambda_function_url" "worker_aws" {
  function_name      = aws_lambda_function.worker_aws.function_name
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "worker_aws_function_url" {
  statement_id           = "AllowPublicFunctionUrlInvoke"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.worker_aws.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "worker_aws_invoke" {
  statement_id  = "AllowPublicFunctionInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.worker_aws.function_name
  principal     = "*"
}

# 6. Separate Least-Privilege IAM Roles (Agent = propose-only, Commit Controller = apply-only)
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
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["dynamodb:Query", "dynamodb:Scan", "dynamodb:GetItem"]
        Resource = [aws_dynamodb_table.traffic_features.arn]
      },
      {
        Effect   = "Allow"
        Action   = ["cloudwatch:GetMetricData"]
        Resource = "*"
      }
    ]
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

resource "aws_iam_role_policy" "commit_controller_policy" {
  name = "commit-controller-audit-and-state"
  role = aws_iam_role.commit_controller_apply.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetObject", "s3:ListBucket"]
        Resource = [aws_s3_bucket.decision_log.arn, "${aws_s3_bucket.decision_log.arn}/*"]
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem", "dynamodb:GetItem", "dynamodb:Query", "dynamodb:Scan"]
        Resource = [aws_dynamodb_table.traffic_features.arn, aws_dynamodb_table.tenants.arn]
      },
      {
        Effect   = "Allow"
        Action   = ["sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage"]
        Resource = [aws_sqs_queue.telemetry.arn]
      }
    ]
  })
}

# 7. Optional GitHub Actions OIDC Provider (No long-lived IAM access keys)
resource "aws_iam_openid_connect_provider" "github" {
  count           = var.create_github_oidc ? 1 : 0
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1"]
}

# 8. Budget Guardrail Alert ($0.01 alert in dev)
resource "aws_budgets_budget" "daily_spend_guard" {
  name         = "spendshield-daily-cap-${var.environment}"
  budget_type  = "COST"
  limit_amount = tostring(var.daily_budget_usd)
  limit_unit   = "USD"
  time_unit    = "DAILY"

  dynamic "notification" {
    for_each = var.alert_email != "" ? [1] : []
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = 100
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.alert_email]
    }
  }
}

output "decision_log_bucket" {
  value = aws_s3_bucket.decision_log.bucket
}

output "kms_key_arn" {
  value = var.enable_kms ? aws_kms_key.decision_log[0].arn : ""
}

output "telemetry_queue_url" {
  value = aws_sqs_queue.telemetry.url
}

output "traffic_features_table" {
  value = aws_dynamodb_table.traffic_features.name
}

output "tenants_table" {
  value = aws_dynamodb_table.tenants.name
}

output "worker_aws_url" {
  value = aws_lambda_function_url.worker_aws.function_url
}

output "worker_aws_function_name" {
  value = aws_lambda_function.worker_aws.function_name
}
