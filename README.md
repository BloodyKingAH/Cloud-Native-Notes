# Cloud-Native Notes — End-to-End DevSecOps & GitOps Platform

A production-style, containerized **Flask + PostgreSQL** web application deployed through an automated **DevSecOps CI/CD**, **Kubernetes**, **Blue-Green GitOps**, **Observability**, **Terraform IaC**, and **AI Log Analysis** pipeline.

---

## Architecture Overview

```mermaid
flowchart LR
    Dev[Developer / Git Flow] -->|Push to main| GH[GitHub Repo]
    GH -->|SCM Trigger| Jenkins[Jenkins CI/CD]
    subgraph DevSecOps CI
        Jenkins --> Pytest[Pytest + Coverage]
        Pytest --> TrivyFS[Trivy FS & IaC Scan]
        TrivyFS --> Sonar[SonarQube Quality Gate]
        Sonar --> Build[Multi-Stage Non-Root Docker Build]
        Build --> TrivyImg[Trivy Image CVE Scan]
    end
    TrivyImg -->|Credentials Push| Hub[(Docker Hub)]
    GH -->|GitOps Sync| Argo[ArgoCD]
    subgraph Kubernetes Cluster - kind
        Ingress[NGINX Ingress :80] --> ActiveSvc[Active Service]
        ActiveSvc -.->|Blue 1.0.0| Blue[notes-app-blue]
        ActiveSvc ==>|Green 1.0.1| Green[notes-app-green + HPA]
        Blue & Green --> PG[(PostgreSQL 16 + PVC)]
        Cron[Backup CronJob] --> PG
        Argo --> Blue & Green & ActiveSvc
        Prom[Prometheus] -->|Scrape /metrics| Blue & Green
        Grafana[Grafana] --> Prom
        TF[Terraform IaC] -->|Quota, LimitRange, NetworkPolicy| PG
    end
    AI[AI Log Analyzer] -->|kubectl logs| Blue & Green
```

---

## Tech Stack & Engineering Controls

| Layer | Technologies & Implementation |
| :--- | :--- |
| **Application** | Python 3.12, Flask, Gunicorn, JWT Auth, PostgreSQL 16, `/health` & `/metrics` endpoints |
| **Containerization** | Multi-stage `Dockerfile`, non-root runtime user (`uid=1001`), `.dockerignore`, Docker Compose |
| **CI & DevSecOps** | Declarative `Jenkinsfile`, Pytest + Cobertura/JUnit reports, SonarQube Quality Gate, Trivy FS & Image CVE scanning |
| **Orchestration** | Kubernetes (`kind`), least-privilege RBAC (`ServiceAccount`, `Role`, `RoleBinding`), NGINX Ingress, Metrics Server + HPA |
| **Packaging & GitOps** | Parameterized Helm chart (`helm/cloud-native-notes`), ArgoCD automated self-healing Blue-Green deployment |
| **Observability** | Prometheus Kubernetes pod auto-discovery + alerting rules, Grafana auto-provisioned datasource & dashboard |
| **Data & IaC** | Automated daily PostgreSQL `pg_dump` `CronJob` with 7-day retention, Terraform `ResourceQuota`, `LimitRange`, and zero-trust `NetworkPolicy` |
| **AIOps** | `scripts/ai_log_analyzer.py` — template surprisal scoring, Z-score latency outlier detection, fault playbooks, optional Gemini API summary |

---

## Repository Structure

```text
.
├── app/                         # Flask application, routes, models, Prometheus metrics
├── tests/                       # Pytest API tests + AI log analyzer unit tests
├── ci/                          # Custom Jenkins Dockerfile & memory-capped Jenkins/SonarQube Compose
├── k8s/
│   ├── kind-config.yaml         # Ingress-ready local Kubernetes cluster config
│   ├── base/                    # Namespace, RBAC, ConfigMap, Secret template, Postgres, Ingress, HPA
│   ├── blue-green/              # ArgoCD-managed Blue (1.0.0) & Green (1.0.1) manifests
│   ├── backup/                  # PostgreSQL backup PVC & daily CronJob
│   └── monitoring/              # Prometheus RBAC/config/alerts & auto-provisioned Grafana
├── helm/cloud-native-notes/     # Reusable Helm chart
├── argocd/application.yaml      # ArgoCD GitOps Application pointing to k8s/blue-green
├── terraform/                   # Kubernetes ResourceQuota, LimitRange & DB NetworkPolicy
├── scripts/ai_log_analyzer.py   # AIOps log anomaly & incident triage engine
├── Dockerfile                   # Multi-stage non-root production image
├── docker-compose.yml           # Local full-stack development environment
├── Jenkinsfile                  # 6-stage DevSecOps pipeline
└── sonar-project.properties     # SonarQube static analysis & coverage configuration
```

---

## Quick Verification Commands

```bash
# 1. Check live Blue-Green routing through NGINX Ingress
curl -s http://localhost/health | jq

# 2. Verify RBAC least-privilege isolation
kubectl auth can-i get configmaps -n cloudnotes --as=system:serviceaccount:cloudnotes:notes-app-sa  # yes
kubectl auth can-i get secrets    -n cloudnotes --as=system:serviceaccount:cloudnotes:notes-app-sa  # no

# 3. Verify ArgoCD GitOps sync, HPA, Backup CronJob, and Terraform policies
kubectl get applications -n argocd
kubectl get hpa,cronjob,resourcequota,limitrange,networkpolicy -n cloudnotes

# 4. Run the AI Log Anomaly Analyzer against live pods
python3 scripts/ai_log_analyzer.py --namespace cloudnotes --selector app=notes-app --tail 100

# 5. Validate Helm chart & Terraform configuration
helm lint helm/cloud-native-notes
terraform -chdir=terraform validate
```

---

## Security & Secret Hygiene

- Zero credentials committed to Git: `.env`, `k8s/base/secret.yaml`, `reports/`, and `*.tfstate` are strictly excluded in `.gitignore`.
- Container images run as unprivileged `appuser` (`uid=1001`) with `allowPrivilegeEscalation: false` and all Linux capabilities dropped.
- PostgreSQL ingress is restricted via Terraform-managed `NetworkPolicy` exclusively to `notes-app` and `postgres-backup` pods.
