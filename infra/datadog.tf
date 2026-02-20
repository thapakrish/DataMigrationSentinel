# ---------------------------------------------------------------------------
# Step 1: Get the external_id from Datadog before creating the role
# ---------------------------------------------------------------------------

resource "datadog_integration_aws" "main" {
  account_id = data.aws_caller_identity.current.account_id
  role_name  = "${var.project_name}-datadog-integration"

  filter_tags = ["project:${var.project_name}"]
  account_specific_namespace_rules = {
    dms = true
    s3  = true
    rds = true
  }
}

# ---------------------------------------------------------------------------
# Step 2: IAM Role for Datadog AWS Integration (uses external_id from above)
# ---------------------------------------------------------------------------

resource "aws_iam_role" "datadog_integration" {
  name = "${var.project_name}-datadog-integration"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          AWS = "arn:aws:iam::464622532012:root"
        }
        Action = "sts:AssumeRole"
        Condition = {
          StringEquals = {
            "sts:ExternalId" = datadog_integration_aws.main.external_id
          }
        }
      }
    ]
  })

  tags = {
    Name = "${var.project_name}-datadog-integration"
  }
}

resource "aws_iam_role_policy_attachment" "datadog_core" {
  role       = aws_iam_role.datadog_integration.name
  policy_arn = "arn:aws:iam::aws:policy/SecurityAudit"
}

resource "aws_iam_role_policy" "datadog_extra" {
  name = "${var.project_name}-datadog-extra"
  role = aws_iam_role.datadog_integration.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "cloudwatch:GetMetricData",
          "cloudwatch:GetMetricStatistics",
          "cloudwatch:ListMetrics",
          "logs:DescribeLogGroups",
          "logs:DescribeLogStreams",
          "logs:FilterLogEvents",
          "logs:GetLogEvents",
          "dms:DescribeReplicationTasks",
          "dms:DescribeTableStatistics",
          "dms:DescribeReplicationInstances",
          "s3:ListBucket",
          "s3:GetBucketLocation",
          "s3:GetBucketTagging",
          "tag:GetResources",
          "tag:GetTagKeys",
          "tag:GetTagValues",
        ]
        Resource = "*"
      }
    ]
  })
}

# ---------------------------------------------------------------------------
# Datadog Forwarder Lambda (ships CloudWatch Logs → Datadog)
# ---------------------------------------------------------------------------

resource "aws_cloudformation_stack" "datadog_forwarder" {
  name         = "${var.project_name}-datadog-forwarder"
  capabilities = ["CAPABILITY_IAM", "CAPABILITY_NAMED_IAM", "CAPABILITY_AUTO_EXPAND"]
  template_url = "https://datadog-cloudformation-template.s3.amazonaws.com/aws/forwarder/latest.yaml"

  parameters = {
    DdApiKey     = var.datadog_api_key
    DdSite       = "datadoghq.com"
    FunctionName = "${var.project_name}-datadog-forwarder"
  }
}

# ---------------------------------------------------------------------------
# Subscribe DMS CloudWatch Logs to Forwarder
# ---------------------------------------------------------------------------

resource "aws_lambda_permission" "allow_cloudwatch_dms" {
  statement_id  = "AllowDMSLogInvocation"
  action        = "lambda:InvokeFunction"
  function_name = "${var.project_name}-datadog-forwarder"
  principal     = "logs.${var.aws_region}.amazonaws.com"
  source_arn    = "arn:aws:logs:${var.aws_region}:${data.aws_caller_identity.current.account_id}:log-group:dms-tasks-${var.project_name}-replication:*"

  depends_on = [aws_cloudformation_stack.datadog_forwarder]
}

resource "aws_cloudwatch_log_subscription_filter" "dms_to_datadog" {
  name            = "${var.project_name}-dms-to-datadog"
  log_group_name  = "dms-tasks-${var.project_name}-replication"
  filter_pattern  = ""
  destination_arn = aws_cloudformation_stack.datadog_forwarder.outputs["DatadogForwarderArn"]

  depends_on = [aws_lambda_permission.allow_cloudwatch_dms]
}
