variable "kubeconfig_path" {
  description = "Path to kubeconfig file"
  type        = string
  default     = "~/.kube/config"
}

variable "kube_context" {
  description = "Kubernetes context for local kind cluster"
  type        = string
  default     = "kind-cloudnotes"
}

variable "app_namespace" {
  description = "Target application namespace"
  type        = string
  default     = "cloudnotes"
}
