resource "aws_db_parameter_group" "postgres" {
  family = "postgres16"
  name   = "${var.project_name}-pg-params"

  parameter {
    name         = "rds.logical_replication"
    value        = "1"
    apply_method = "pending-reboot"
  }

  parameter {
    name         = "wal_sender_timeout"
    value        = "0"
    apply_method = "pending-reboot"
  }

  tags = {
    Name = "${var.project_name}-pg-params"
  }
}

resource "aws_db_instance" "source" {
  identifier     = "${var.project_name}-source"
  engine         = "postgres"
  engine_version = "16.6"
  instance_class = "db.t4g.micro"

  allocated_storage = 20
  storage_type      = "gp3"

  db_name  = var.db_name
  username = var.db_username
  password = var.db_password

  db_subnet_group_name   = aws_db_subnet_group.aurora.name
  vpc_security_group_ids = [aws_security_group.aurora.id]
  parameter_group_name   = aws_db_parameter_group.postgres.name

  publicly_accessible = true
  skip_final_snapshot = true
  apply_immediately   = true
  multi_az            = false

  tags = {
    Name = "${var.project_name}-source"
  }
}
