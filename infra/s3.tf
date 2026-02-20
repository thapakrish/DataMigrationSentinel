resource "aws_s3_bucket" "dms_target" {
  bucket        = "${var.project_name}-cdc-output-${data.aws_caller_identity.current.account_id}"
  force_destroy = true

  tags = {
    Name = "${var.project_name}-cdc-output"
  }
}

data "aws_caller_identity" "current" {}
