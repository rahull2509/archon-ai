variable "environment" {
  description = "Deployment environment name (staging or production)."
  type        = string
  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "environment must be 'staging' or 'production'."
  }
}

variable "aws_region" {
  description = "AWS region for primary deployment (data residency compliant)."
  type        = string
  default     = "us-east-1"
}

variable "vpc_cidr" {
  description = "CIDR block for the 3-AZ Archon VPC."
  type        = string
  default     = "10.40.0.0/16"
}

variable "api_image_uri" {
  description = "Immutable ECR image URI tagged by git SHA for archon-api."
  type        = string
}

variable "web_image_uri" {
  description = "Immutable ECR image URI tagged by git SHA for archon-web."
  type        = string
}

variable "acm_certificate_arn" {
  description = "ACM TLS certificate ARN for HTTPS ALB listener."
  type        = string
}

variable "rds_instance_class" {
  description = "RDS PostgreSQL 16 + PostGIS instance class."
  type        = string
  default     = "db.r6g.large"
}

variable "api_desired_count" {
  description = "Baseline ECS Fargate task count for archon-api."
  type        = number
  default     = 2
}

variable "web_desired_count" {
  description = "Baseline ECS Fargate task count for archon-web."
  type        = number
  default     = 2
}
