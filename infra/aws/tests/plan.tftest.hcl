mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["eu-west-1a", "eu-west-1b", "eu-west-1c"] }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
}

variables {
  environment = "staging"
  admin_cidrs = ["203.0.113.0/24"]
}

run "staging_is_small" {
  command = plan
  assert {
    condition     = length(aws_nat_gateway.main) == 1 && !aws_db_instance.main.multi_az
    error_message = "Staging must use one NAT gateway and a single database instance."
  }
}

run "production_survives_a_zone" {
  command = plan
  variables { environment = "production" }
  assert {
    condition     = length(aws_nat_gateway.main) == 3 && aws_db_instance.main.multi_az
    error_message = "Production must have a NAT gateway per zone and a standby database."
  }
  assert {
    condition     = aws_mq_broker.main.deployment_mode == "CLUSTER_MULTI_AZ" && aws_db_instance.main.deletion_protection
    error_message = "Production needs a broker cluster and a database protected from deletion."
  }
}

run "data_is_private_and_encrypted" {
  command = plan
  assert {
    condition     = !aws_mq_broker.main.publicly_accessible && !aws_db_instance.main.publicly_accessible
    error_message = "The broker and the database must not be public."
  }
  assert {
    condition     = aws_db_instance.main.storage_encrypted && aws_db_instance.main.manage_master_user_password
    error_message = "The database must be encrypted, with a password managed by AWS."
  }
}

run "open_kubernetes_api_is_refused" {
  command = plan
  variables { admin_cidrs = ["0.0.0.0/0"] }
  expect_failures = [var.admin_cidrs]
}

run "unknown_environment_is_refused" {
  command = plan
  variables { environment = "test" }
  expect_failures = [var.environment]
}
