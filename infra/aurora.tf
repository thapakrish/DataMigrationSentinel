resource "aws_rds_cluster_parameter_group" "aurora_pg" {
  family = "aurora-postgresql16"
  name   = "${var.project_name}-aurora-pg-params"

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
    Name = "${var.project_name}-aurora-params"
  }
}

resource "aws_rds_cluster" "source" {
  cluster_identifier              = "${var.project_name}-source"
  engine                          = "aurora-postgresql"
  engine_version                  = "16.4"
  database_name                   = var.db_name
  master_username                 = var.db_username
  master_password                 = var.db_password
  db_subnet_group_name            = aws_db_subnet_group.aurora.name
  vpc_security_group_ids          = [aws_security_group.aurora.id]
  db_cluster_parameter_group_name = aws_rds_cluster_parameter_group.aurora_pg.name
  skip_final_snapshot             = true
  apply_immediately               = true

  tags = {
    Name = "${var.project_name}-source"
  }
}

resource "aws_rds_cluster_instance" "source" {
  identifier          = "${var.project_name}-source-instance"
  cluster_identifier  = aws_rds_cluster.source.id
  instance_class      = "db.r6g.large"
  engine              = aws_rds_cluster.source.engine
  engine_version      = aws_rds_cluster.source.engine_version
  publicly_accessible = true

  tags = {
    Name = "${var.project_name}-source-instance"
  }
}
