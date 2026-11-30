# Cloud-Native Notes Application — End-to-End DevOps Capstone (ENSP461)

**Project Title:** Design and Implementation of an End-to-End DevOps Pipeline for Cloud-Native Application Deployment  
**Course:** DevOps & Automation Lab (`ENSP461`) | **Program:** B.Tech CSE (Semester VII)  
**GitHub Repository:** https://github.com/BloodyKingAH/cloud-native-notes-devops  
**Docker Hub Image:** `vanshdhaka/cloud-native-notes`

## Architecture Overview
Developer -> GitHub -> Jenkins (CI + Pytest Coverage + SonarQube + Trivy) -> Docker Hub -> Kubernetes (kind + RBAC + HPA + Ingress + Blue-Green) -> ArgoCD (GitOps) -> Prometheus/Grafana & EFK Logging -> End User

## Release Channel
- Active Strategy: Blue-Green Deployment (v1.0.0)
- Pipeline Status: Blue Environment Staging Ready & Green Environment Verified (v1.0.1)

## Quick Local Run
~~~bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -v --cov=app
cp .env.example .env
gunicorn --bind 0.0.0.0:5000 --workers 2 wsgi:app
~~~
