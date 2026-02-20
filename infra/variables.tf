variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "us-west-2"
}

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
  default     = "dms-sentinel"
}

variable "db_name" {
  description = "Aurora database name"
  type        = string
  default     = "sentinel"
}

variable "db_username" {
  description = "Aurora master username"
  type        = string
  default     = "sentinel_admin"
}

variable "db_password" {
  description = "Aurora master password"
  type        = string
  sensitive   = true
}

variable "datadog_api_key" {
  description = "Datadog API key"
  type        = string
  sensitive   = true
}

variable "datadog_app_key" {
  description = "Datadog Application key"
  type        = string
  sensitive   = true
}
