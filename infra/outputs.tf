output "rds_endpoint" {
  description = "RDS PostgreSQL endpoint for connections"
  value       = aws_db_instance.source.address
}

output "rds_port" {
  description = "RDS PostgreSQL port"
  value       = aws_db_instance.source.port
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
