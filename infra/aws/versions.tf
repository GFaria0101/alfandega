terraform {
  required_version = ">= 1.11"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.75" }
    random = { source = "hashicorp/random", version = "~> 3.9" }
  }
  # Each environment has its own state: terraform init -backend-config=<environment>.s3.tfbackend
  # backend "s3" { encrypt = true, use_lockfile = true }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = "alfandega", Environment = var.environment, ManagedBy = "terraform" }
  }
}
