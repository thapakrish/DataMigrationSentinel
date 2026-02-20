resource "aws_dms_replication_instance" "main" {
  replication_instance_id     = "${var.project_name}-replication"
  replication_instance_class  = "dms.t3.small"
  allocated_storage           = 20
  vpc_security_group_ids      = [aws_security_group.dms.id]
  replication_subnet_group_id = aws_dms_replication_subnet_group.dms.id
  publicly_accessible         = true
  multi_az                    = false

  tags = {
    Name = "${var.project_name}-replication"
  }

  depends_on = [
    aws_iam_role.dms_vpc_role,
    aws_iam_role_policy_attachment.dms_vpc_role,
    aws_iam_role.dms_cloudwatch_role,
    aws_iam_role_policy_attachment.dms_cloudwatch_role,
  ]
}

resource "aws_dms_endpoint" "source" {
  endpoint_id   = "${var.project_name}-pg-source"
  endpoint_type = "source"
  engine_name   = "postgres"

  server_name   = aws_db_instance.source.address
  port          = 5432
  database_name = var.db_name
  username      = var.db_username
  password      = var.db_password
  ssl_mode      = "require"

  tags = {
    Name = "${var.project_name}-pg-source"
  }
}

resource "aws_dms_endpoint" "target" {
  endpoint_id   = "${var.project_name}-s3-target"
  endpoint_type = "target"
  engine_name   = "s3"

  s3_settings {
    bucket_name             = aws_s3_bucket.dms_target.bucket
    service_access_role_arn = aws_iam_role.dms_s3_role.arn
    data_format             = "parquet"
    parquet_version         = "parquet-2-0"
    timestamp_column_name   = "dms_timestamp"
    cdc_path                = "cdc/"
  }

  extra_connection_attributes = "includeOpForFullLoad=true;"

  tags = {
    Name = "${var.project_name}-s3-target"
  }
}

resource "aws_dms_replication_task" "cdc" {
  replication_task_id      = "${var.project_name}-cdc-task"
  replication_instance_arn = aws_dms_replication_instance.main.replication_instance_arn
  source_endpoint_arn      = aws_dms_endpoint.source.endpoint_arn
  target_endpoint_arn      = aws_dms_endpoint.target.endpoint_arn
  migration_type           = "full-load-and-cdc"
  start_replication_task   = true

  table_mappings = jsonencode({
    rules = [
      {
        rule-type = "selection"
        rule-id   = "1"
        rule-name = "select-all-public"
        object-locator = {
          schema-name = "public"
          table-name  = "%"
        }
        rule-action = "include"
      }
    ]
  })

  replication_task_settings = jsonencode({
    TargetMetadata = {
      TargetSchema       = ""
      SupportLobs        = true
      FullLobMode        = false
      LobChunkSize       = 64
      LimitedSizeLobMode = true
      LobMaxSize         = 32
    }
    Logging = {
      EnableLogging = true
      LogComponents = [
        { Id = "TRANSFORMATION", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "SOURCE_UNLOAD", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "IO", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "TARGET_LOAD", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "PERFORMANCE", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "SOURCE_CAPTURE", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "SORTER", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "REST_SERVER", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "VALIDATOR_EXT", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "TARGET_APPLY", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "TASK_MANAGER", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "TABLES_MANAGER", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "METADATA_MANAGER", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "FILE_FACTORY", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "COMMON", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "ADDONS", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "DATA_STRUCTURE", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "COMMUNICATION", Severity = "LOGGER_SEVERITY_DEFAULT" },
        { Id = "FILE_TRANSFER", Severity = "LOGGER_SEVERITY_DEFAULT" }
      ]
    }
    ChangeProcessingTuning = {
      BatchApplyEnabled = false
    }
    ErrorBehavior = {
      DataErrorPolicy          = "LOG_ERROR"
      DataTruncationErrorPolicy = "LOG_ERROR"
      DataErrorEscalationPolicy = "SUSPEND_TABLE"
      DataErrorEscalationCount  = 1
      TableErrorPolicy         = "SUSPEND_TABLE"
      TableErrorEscalationPolicy = "STOP_TASK"
      TableErrorEscalationCount  = 1
      ApplyErrorDeletePolicy   = "LOG_ERROR"
      ApplyErrorInsertPolicy   = "LOG_ERROR"
      ApplyErrorUpdatePolicy   = "LOG_ERROR"
      ApplyErrorEscalationPolicy = "STOP_TASK"
      ApplyErrorEscalationCount  = 1
    }
    ChangeProcessingDdlHandlingPolicy = {
      HandleSourceTableDropped   = true
      HandleSourceTableTruncated = true
      HandleSourceTableAltered   = false
    }
  })

  tags = {
    Name = "${var.project_name}-cdc-task"
  }
}
