output "managed_namespace" {
  value = var.app_namespace
}

output "quota_name" {
  value = kubernetes_resource_quota_v1.cloudnotes_quota.metadata[0].name
}

output "limit_range_name" {
  value = kubernetes_limit_range_v1.cloudnotes_limits.metadata[0].name
}

output "network_policy_name" {
  value = kubernetes_network_policy_v1.postgres_zero_trust.metadata[0].name
}
