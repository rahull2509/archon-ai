terraform {
  required_version = ">= 1.9.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }

  # Configure remote S3 + DynamoDB state locking per environment via backend-config:
  #   terraform init -backend-config=env/prod.s3.tfbackend
  backend "s3" {}
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "archon-ai"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
