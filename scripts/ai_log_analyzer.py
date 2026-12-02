#!/usr/bin/env python3
"""
AI-Assisted Kubernetes Log Anomaly Analyzer for Cloud-Native Notes.

Capabilities:
1. Fetches live pod logs from Kubernetes (kubectl) or reads a local log file.
2. Normalizes raw logs into structural templates and flags rare events via
   information-theoretic rarity scoring (-log2(p)).
3. Detects HTTP 4xx/5xx bursts, Python/PostgreSQL exceptions, and latency outliers
   using statistical Z-score thresholds.
4. Maps detected fault signatures to actionable Kubernetes/ArgoCD playbooks.
5. Optionally enriches the triage summary via the Gemini API if GEMINI_API_KEY is set.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Regex normalizers for log template extraction
TEMPLATE_PATTERNS = [
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\b"), "<TIMESTAMP>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<IP>"),
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "<UUID>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<HEX>"),
    (re.compile(r"\b\d+(?:\.\d+)?ms\b"), "<LATENCY>"),
    (re.compile(r"\b\d+\b"), "<NUM>"),
]

HTTP_STATUS_RE = re.compile(r'"\s+([1-5]\d{2})\s+')
LATENCY_MS_RE = re.compile(r"(?:latency|duration|time)[=:\s]+(\d+(?:\.\d+)?)\s*ms", re.IGNORECASE)

FAULT_PLAYBOOKS = [
    {
        "name": "Database Connectivity Failure",
        "pattern": re.compile(r"(OperationalError|could not connect to server|connection refused|psycopg2|timeout expired)", re.IGNORECASE),
        "severity": "CRITICAL",
        "remediation": (
            "Verify PostgreSQL readiness (`kubectl get pods -n cloudnotes -l app=postgres`), "
            "confirm `postgres-allow-app-and-backup` NetworkPolicy labels match `app=notes-app`, "
            "and check `cloudnotes-secret` credentials."
        ),
    },
    {
        "name": "Application Runtime Exception",
        "pattern": re.compile(r"(Traceback \(most recent call last\)|Internal Server Error|Unhandled exception|KeyError|TypeError|ValueError)", re.IGNORECASE),
        "severity": "HIGH",
        "remediation": (
            "Inspect the offending commit in GitHub and trigger an immediate Blue-Green rollback "
            "by reverting `k8s/blue-green/service-active.yaml` to the previous healthy color via ArgoCD."
        ),
    },
    {
        "name": "Memory Pressure / OOM Risk",
        "pattern": re.compile(r"(MemoryError|OOMKilled|SIGKILL|worker timeout|out of memory)", re.IGNORECASE),
        "severity": "CRITICAL",
        "remediation": (
            "Check Grafana pod resident memory panels (`NotesAppHighMemory` alert), inspect Gunicorn "
            "worker memory leaks, or raise container limits in `k8s/blue-green/` and Terraform `LimitRange`."
        ),
    },
    {
        "name": "Authentication / Security Anomaly",
        "pattern": re.compile(r'(Invalid token|SignatureExpired|Unauthorized|SQL injection|forbidden|status(?:_code)?"?[:=\s]+(?:401|403)\b|"\s+(?:401|403)\s+)', re.IGNORECASE),
        "severity": "MEDIUM",
        "remediation": (
            "Audit source IPs in NGINX Ingress logs, verify `JWT_SECRET_KEY` consistency across "
            "Blue and Green deployments, and consider enabling NGINX rate-limiting annotations."
        ),
    },
]


def fetch_k8s_logs(namespace: str, selector: str, tail: int) -> list[str]:
    cmd = [
        "kubectl",
        "logs",
        "-n",
        namespace,
        "-l",
        selector,
        f"--tail={tail}",
        "--prefix=true",
        "--ignore-errors=true",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"kubectl logs failed: {result.stderr.strip()}")
    return [line for line in result.stdout.splitlines() if line.strip()]


def normalize_line(line: str) -> str:
    template = line.strip()
    for pattern, token in TEMPLATE_PATTERNS:
        template = pattern.sub(token, template)
    return template


def analyze_logs(lines: list[str]) -> dict[str, Any]:
    total_lines = len(lines)
    if total_lines == 0:
        return {
            "total_lines": 0,
            "health_score": 100,
            "status": "NO_DATA",
            "http_status_counts": {},
            "fault_matches": [],
            "rare_templates": [],
            "latency_anomalies": [],
            "recommendations": ["No log lines captured; verify pod activity or send test traffic."],
        }

    status_counts: Counter[str] = Counter()
    template_counts: Counter[str] = Counter()
    template_samples: dict[str, str] = {}
    latencies: list[tuple[float, str]] = []
    fault_hits: dict[str, dict[str, Any]] = {}

    for line in lines:
        tmpl = normalize_line(line)
        template_counts[tmpl] += 1
        template_samples.setdefault(tmpl, line)

        http_match = HTTP_STATUS_RE.search(line)
        if http_match:
            code = http_match.group(1)
            status_counts[f"{code[0]}xx"] += 1

        lat_match = LATENCY_MS_RE.search(line)
        if lat_match:
            latencies.append((float(lat_match.group(1)), line))

        for rule in FAULT_PLAYBOOKS:
            if rule["pattern"].search(line):
                entry = fault_hits.setdefault(
                    rule["name"],
                    {
                        "name": rule["name"],
                        "severity": rule["severity"],
                        "count": 0,
                        "sample": line[:200],
                        "remediation": rule["remediation"],
                    },
                )
                entry["count"] += 1

    # Information-theoretic rarity detection (Drain/IDF style)
    rare_templates = []
    for tmpl, count in template_counts.items():
        prob = count / total_lines
        surprisal = -math.log2(prob)
        if total_lines >= 10 and count <= 2 and surprisal >= 3.0:
            rare_templates.append(
                {
                    "template": tmpl[:180],
                    "count": count,
                    "surprisal_bits": round(surprisal, 2),
                    "sample": template_samples[tmpl][:180],
                }
            )
    rare_templates.sort(key=lambda item: item["surprisal_bits"], reverse=True)

    # Statistical Z-score latency anomaly detection
    latency_anomalies = []
    if len(latencies) >= 5:
        values = [val for val, _ in latencies]
        mean_ms = statistics.mean(values)
        stdev_ms = statistics.pstdev(values)
        if stdev_ms > 0:
            for val, raw in latencies:
                z_score = (val - mean_ms) / stdev_ms
                if z_score >= 2.0 and val >= 200.0:
                    latency_anomalies.append(
                        {"latency_ms": val, "z_score": round(z_score, 2), "sample": raw[:180]}
                    )

    # Compute overall health score (0-100)
    penalty = 0
    for hit in fault_hits.values():
        if hit["severity"] == "CRITICAL":
            penalty += 35
        elif hit["severity"] == "HIGH":
            penalty += 25
        else:
            penalty += 10
    penalty += min(status_counts.get("5xx", 0) * 5, 30)
    penalty += min(len(latency_anomalies) * 5, 15)
    health_score = max(0, 100 - penalty)

    if health_score >= 85:
        status = "HEALTHY"
    elif health_score >= 60:
        status = "DEGRADED"
    else:
        status = "CRITICAL"

    recommendations = [hit["remediation"] for hit in fault_hits.values()]
    if status_counts.get("5xx", 0) > 0:
        recommendations.append("Investigate HTTP 5xx responses and inspect Prometheus/Grafana error spikes.")
    if latency_anomalies:
        recommendations.append("Review slow database queries and verify HPA scaling headroom (`kubectl get hpa -n cloudnotes`).")
    if not recommendations:
        recommendations.append("All monitored log signals are nominal. No operator action required.")

    return {
        "total_lines": total_lines,
        "health_score": health_score,
        "status": status,
        "http_status_counts": dict(status_counts),
        "fault_matches": list(fault_hits.values()),
        "rare_templates": rare_templates[:5],
        "latency_anomalies": latency_anomalies[:5],
        "recommendations": recommendations,
    }


def query_llm_summary(report: dict[str, Any]) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None

    prompt = (
        "You are a senior SRE. Given this JSON log triage digest from a Flask + PostgreSQL "
        "Kubernetes Blue-Green cluster, write a crisp 3-sentence executive incident summary "
        "and top priority action:\n"
        f"{json.dumps(report, indent=2)}"
    )
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={api_key}"
    )
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return body["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (urllib.error.URLError, KeyError, IndexError, TimeoutError):
        return None


def render_markdown(report: dict[str, Any], source: str, llm_summary: str | None = None) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# AI Log Anomaly Analysis Report",
        "",
        f"- **Generated:** {now}",
        f"- **Source:** `{source}`",
        f"- **Lines Analyzed:** {report['total_lines']}",
        f"- **Cluster Health Score:** **{report['health_score']}/100 ({report['status']})**",
        "",
        "## HTTP Status Distribution",
        f"`{json.dumps(report['http_status_counts'] or {'info': 'no HTTP access lines matched'})}`",
        "",
        "## Detected Fault Signatures",
    ]
    if report["fault_matches"]:
        for hit in report["fault_matches"]:
            lines.append(
                f"- **[{hit['severity']}] {hit['name']}** ({hit['count']} occurrences) — Sample: `{hit['sample']}`"
            )
    else:
        lines.append("- None detected.")

    lines.extend(["", "## Statistical Latency Outliers (Z-Score >= 2.0)"])
    if report["latency_anomalies"]:
        for item in report["latency_anomalies"]:
            lines.append(f"- **{item['latency_ms']} ms** (z={item['z_score']}) — `{item['sample']}`")
    else:
        lines.append("- None detected.")

    lines.extend(["", "## High-Surprisal Rare Log Templates"])
    if report["rare_templates"]:
        for item in report["rare_templates"]:
            lines.append(
                f"- `{item['template']}` (count={item['count']}, surprisal={item['surprisal_bits']} bits)"
            )
    else:
        lines.append("- None detected.")

    lines.extend(["", "## Actionable Remediation Playbooks"])
    for rec in report["recommendations"]:
        lines.append(f"- {rec}")

    if llm_summary:
        lines.extend(["", "## Optional LLM Executive Summary", llm_summary])

    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="AI Log Anomaly Analyzer for Cloud-Native Notes")
    parser.add_argument("--namespace", default="cloudnotes", help="Kubernetes namespace")
    parser.add_argument("--selector", default="app=notes-app", help="Pod label selector")
    parser.add_argument("--tail", type=int, default=200, help="Lines per pod to inspect")
    parser.add_argument("--file", type=Path, help="Analyze a local log file instead of kubectl")
    parser.add_argument("--output", type=Path, default=Path("reports/ai_log_report.md"), help="Output Markdown report path")
    parser.add_argument("--llm", action="store_true", help="Enrich report with Gemini API if GEMINI_API_KEY is set")
    args = parser.parse_args()

    if args.file:
        raw_lines = args.file.read_text(encoding="utf-8").splitlines()
        source = str(args.file)
    else:
        raw_lines = fetch_k8s_logs(args.namespace, args.selector, args.tail)
        source = f"k8s://{args.namespace}?selector={args.selector}"

    report = analyze_logs(raw_lines)
    llm_summary = query_llm_summary(report) if args.llm else None
    markdown = render_markdown(report, source, llm_summary)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
