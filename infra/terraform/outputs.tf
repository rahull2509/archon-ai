output "alb_dns_name" {
  description = "Public HTTPS ALB hostname."
  value       = aws_lb.public.dns_name
}

output "postgres_endpoint" {
  description = "RDS PostgreSQL 16 + PostGIS endpoint."
  value       = aws_db_instance.postgres.endpoint
}

output "redis_primary_endpoint" {
  description = "ElastiCache Redis primary endpoint."
  value       = aws_elasticache_replication_group.redis.primary_endpoint_address
}

output "artifacts_bucket_name" {
  description = "Encrypted S3 bucket for snapshots, exports, and backups."
  value       = aws_s3_bucket.artifacts.bucket
}

output "ecs_cluster_name" {
  description = "ECS Fargate cluster name."
  value       = aws_ecs_cluster.main.name
}
