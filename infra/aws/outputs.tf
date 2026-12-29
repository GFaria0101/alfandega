output "cluster_name" {
  value = aws_eks_cluster.main.name
}

output "database_endpoint" {
  value = aws_db_instance.main.endpoint
}

output "broker_endpoint" {
  description = "amqps:// address for AMQP_URL. The credentials are in the secret."
  value       = aws_mq_broker.main.instances[0].endpoints[0]
}

output "secrets" {
  description = "Secrets for External Secrets to copy into the cluster."
  value = {
    broker   = aws_secretsmanager_secret.broker.arn
    database = aws_db_instance.main.master_user_secret[0].secret_arn
  }
}

output "service_roles" {
  value = { for name, role in aws_iam_role.service : name => role.arn }
}

output "backup_bucket" {
  value = aws_s3_bucket.backups.id
}
