resource "kubernetes_resource_quota_v1" "cloudnotes_quota" {
  metadata {
    name      = "cloudnotes-resource-quota"
    namespace = var.app_namespace
  }

  spec {
    hard = {
      "requests.cpu"    = "2"
      "requests.memory" = "1Gi"
      "limits.cpu"      = "4"
      "limits.memory"   = "2Gi"
      "pods"            = "15"
    }
  }
}

resource "kubernetes_limit_range_v1" "cloudnotes_limits" {
  metadata {
    name      = "cloudnotes-default-limits"
    namespace = var.app_namespace
  }

  spec {
    limit {
      type = "Container"
      default = {
        cpu    = "250m"
        memory = "256Mi"
      }
      default_request = {
        cpu    = "50m"
        memory = "64Mi"
      }
    }
  }
}

resource "kubernetes_network_policy_v1" "postgres_zero_trust" {
  metadata {
    name      = "postgres-allow-app-and-backup"
    namespace = var.app_namespace
  }

  spec {
    pod_selector {
      match_labels = {
        app = "postgres"
      }
    }

    policy_types = ["Ingress"]

    ingress {
      ports {
        protocol = "TCP"
        port     = "5432"
      }

      from {
        pod_selector {
          match_labels = {
            app = "notes-app"
          }
        }
      }

      from {
        pod_selector {
          match_labels = {
            app = "postgres-backup"
          }
        }
      }
    }
  }
}
