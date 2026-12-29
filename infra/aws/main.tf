data "aws_availability_zones" "available" {
  state = "available"
}

data "aws_caller_identity" "current" {}

locals {
  name       = "alfandega-${var.environment}"
  production = var.environment == "production"
  zones      = slice(data.aws_availability_zones.available.names, 0, 3)
  # Staging saves money with one NAT gateway and single instances. Production survives the loss of a zone.
  nat_zones = local.production ? local.zones : slice(local.zones, 0, 1)
}

resource "aws_kms_key" "main" {
  description             = "${local.name}: database, broker, backups and Kubernetes secrets"
  enable_key_rotation     = true
  deletion_window_in_days = 30
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "AccountAdministration"
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }
      Action    = "kms:*"
      Resource  = "*"
    }]
  })
}

resource "aws_kms_alias" "main" {
  name          = "alias/${local.name}"
  target_key_id = aws_kms_key.main.key_id
}
