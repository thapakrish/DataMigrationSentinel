data "aws_iam_policy_document" "dms_assume_role" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["dms.amazonaws.com"]
    }
  }
}

# Check if DMS service roles already exist
data "aws_iam_roles" "dms_vpc_existing" {
  name_regex = "^dms-vpc-role$"
}

data "aws_iam_roles" "dms_cloudwatch_existing" {
  name_regex = "^dms-cloudwatch-logs-role$"
}

locals {
  create_dms_vpc_role        = length(data.aws_iam_roles.dms_vpc_existing.arns) == 0
  create_dms_cloudwatch_role = length(data.aws_iam_roles.dms_cloudwatch_existing.arns) == 0
}

# DMS VPC role — only create if it doesn't already exist
resource "aws_iam_role" "dms_vpc_role" {
  count              = local.create_dms_vpc_role ? 1 : 0
  name               = "dms-vpc-role"
  assume_role_policy = data.aws_iam_policy_document.dms_assume_role.json

  tags = {
    Name = "${var.project_name}-dms-vpc-role"
  }
}

resource "aws_iam_role_policy_attachment" "dms_vpc_role" {
  count      = local.create_dms_vpc_role ? 1 : 0
  role       = aws_iam_role.dms_vpc_role[0].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonDMSVPCManagementRole"
}

# DMS CloudWatch role — only create if it doesn't already exist
resource "aws_iam_role" "dms_cloudwatch_role" {
  count              = local.create_dms_cloudwatch_role ? 1 : 0
  name               = "dms-cloudwatch-logs-role"
  assume_role_policy = data.aws_iam_policy_document.dms_assume_role.json

  tags = {
    Name = "${var.project_name}-dms-cloudwatch-role"
  }
}

resource "aws_iam_role_policy_attachment" "dms_cloudwatch_role" {
  count      = local.create_dms_cloudwatch_role ? 1 : 0
  role       = aws_iam_role.dms_cloudwatch_role[0].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonDMSCloudWatchLogsRole"
}

# DMS S3 target role — allows DMS to write Parquet to S3
resource "aws_iam_role" "dms_s3_role" {
  name               = "${var.project_name}-dms-s3-role"
  assume_role_policy = data.aws_iam_policy_document.dms_assume_role.json

  tags = {
    Name = "${var.project_name}-dms-s3-role"
  }
}

resource "aws_iam_role_policy" "dms_s3_access" {
  name = "${var.project_name}-dms-s3-access"
  role = aws_iam_role.dms_s3_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:DeleteObject",
          "s3:PutObjectTagging"
        ]
        Resource = "${aws_s3_bucket.dms_target.arn}/*"
      },
      {
        Effect = "Allow"
        Action = [
          "s3:ListBucket",
          "s3:GetBucketLocation"
        ]
        Resource = aws_s3_bucket.dms_target.arn
      }
    ]
  })
}
