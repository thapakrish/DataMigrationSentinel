output "aurora_endpoint" {
  description = "Aurora cluster endpoint for connections"
  value       = aws_rds_cluster.source.endpoint
}

output "aurora_reader_endpoint" {
  description = "Aurora cluster reader endpoint"
  value       = aws_rds_cluster.source.reader_endpoint
}

output "aurora_port" {
  description = "Aurora port"
  value       = aws_rds_cluster.source.port
}

output "s3_bucket_name" {
  description = "S3 bucket for CDC Parquet output"
  value       = aws_s3_bucket.dms_target.bucket
}

output "dms_replication_task_arn" {
  description = "DMS replication task ARN"
  value       = aws_dms_replication_task.cdc.replication_task_arn
}

output "dms_replication_instance_arn" {
  description = "DMS replication instance ARN"
  value       = aws_dms_replication_instance.main.replication_instance_arn
}

output "vpc_id" {
  description = "VPC ID"
  value       = aws_vpc.main.id
}

output "db_name" {
  value = var.db_name
}

output "db_username" {
  value = var.db_username
}
