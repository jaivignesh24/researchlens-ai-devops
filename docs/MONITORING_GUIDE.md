# Monitoring Setup Guide — Prometheus, cAdvisor, node-exporter & Grafana

This guide explains how **ResearchLens-AI** monitors application availability, backend health, CPU usage, memory usage, container status, and per-agent AI latency.

---

## 1. Monitoring Architecture

```mermaid
flowchart LR
    BE["backend:8000/metrics"] -->|"10s scrape"| P["Prometheus :9090"]
    CAD["cadvisor:8080/metrics"] -->|"15s scrape"| P
    NE["node-exporter:9100/metrics"] -->|"15s scrape"| P
    P -->|"self scrape"| P
    P -->|"alerts.yml (8 rules)"| A["Alert Rules"]
    G["Grafana :3000"] -->|"PromQL"| P
```

All monitoring components communicate over the private Docker bridge network `monitoring_net`. `cadvisor` and `node-exporter` expose **no public host ports**.

---

## 2. Starting & Accessing the Monitoring Stack

Start the full stack:
```bash
docker compose up --build -d
docker compose ps
```

| UI | URL | Credentials |
|---|---|---|
| Prometheus Targets | `http://localhost:9090/targets` | None (local) |
| Prometheus Alerts | `http://localhost:9090/alerts` | None (local) |
| Grafana Dashboard | `http://localhost:3000` | `admin` / `researchlens` (or `GRAFANA_ADMIN_PASSWORD` from `.env`) |

In Grafana, navigate to **Dashboards → ResearchLens-AI → ResearchLens-AI Overview** (auto-provisioned from `monitoring/grafana/dashboards/research-lens-dashboard.json`).

---

## 3. What Is Monitored (14 Grafana Panels)

| Category | Panel | PromQL Metric / Expression |
|---|---|---|
| **Availability** | Application Availability | `up{job="researchlens-backend"}` |
| **Backend Health** | Backend Health | `research_lens_backend_healthy` (`1` = healthy, `0` = degraded) |
| **Container Status** | Active Containers | `count(time() - container_last_seen{name=~"researchlens-.*"} < 60)` |
| **Container Status** | Container Status table | `(time() - container_last_seen{name=~"researchlens-.*"}) < bool 60` |
| **CPU Usage** | Host CPU Usage (%) | `100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)` |
| **CPU Usage** | Container CPU Usage (%) | `sum by (name) (rate(container_cpu_usage_seconds_total{name=~"researchlens-.*"}[5m])) * 100` |
| **Memory Usage** | Host Memory Usage (%) | `(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100` |
| **Memory Usage** | Container Memory Usage | `container_memory_working_set_bytes{name=~"researchlens-.*"}` |
| **Memory Usage** | Backend Process Memory (RSS) | `process_resident_memory_bytes{job="researchlens-backend"}` |
| **Workload** | Active Analyses | `research_lens_active_analyses` |
| **Workload** | Completed Analyses | `sum(research_lens_analyses_total{status="success"})` |
| **API Performance** | HTTP Request Rate (by status) | `sum by (status) (rate(research_lens_http_requests_total[5m]))` |
| **Agentic AI** | Per-Agent Latency (p95) | `histogram_quantile(0.95, sum by (le, agent) (rate(research_lens_agent_duration_seconds_bucket[10m])))` |
| **AI Quality** | Evidence Verification Outcomes | `sum by (supported) (research_lens_verification_sentences_total)` |

---

## 4. Configured Alert Rules (`monitoring/prometheus/alerts.yml`)

| Alert | Severity | Condition |
|---|---|---|
| `ResearchLensBackendDown` | `critical` | `up{job="researchlens-backend"} == 0` for 1m |
| `ResearchLensBackendUnhealthy` | `critical` | `research_lens_backend_healthy == 0` for 1m |
| `ResearchLensContainerDown` | `critical` | Core container (`backend`/`frontend`/`nginx`) stale > 60s for 2m |
| `ResearchLensHighHttpErrorRate` | `warning` | HTTP 5xx ratio > 5% over 5m |
| `ResearchLensSlowAnalysisPipeline` | `warning` | p95 pipeline latency > 60s over 10m |
| `ResearchLensHighCpuUsage` | `warning` | Host CPU > 85% for 5m |
| `ResearchLensHighMemoryUsage` | `warning` | Host memory > 85% for 5m |
| `ResearchLensHighUnsupportedClaims` | `info` | Unsupported sentence ratio > 50% over 15m |

---

## 5. Generate Live Traffic to Populate Panels
Run the smoke test a couple of times (or upload PDFs in Streamlit):
```bash
python scripts/smoke_test.py --base-url http://127.0.0.1:8000
```
Wait 15–30 seconds and refresh Grafana (`refresh: 15s` is enabled automatically).

---

## 6. Security & Troubleshooting
- **Security:** Change `GRAFANA_ADMIN_PASSWORD` in `.env` before exposing Grafana on AWS EC2 (and restrict port `3000` in your Security Group to **My IP** only).
- **Empty container panels on Windows Docker Desktop:** Verify `cadvisor` target status at `http://localhost:9090/targets`; some Docker Desktop WSL2 configurations expose container IDs instead of names unless cgroup drivers match—on Ubuntu EC2, `name=~"researchlens-.*"` works out of the box.
- **Target `DOWN`:** Check `docker compose logs prometheus backend cadvisor node-exporter`.
- **Kubernetes:** Install `kube-prometheus-stack` via Helm; it replaces Compose's cAdvisor/node-exporter and discovers the backend via the `prometheus.io/*` annotations in `k8s/backend-deployment.yaml`.
