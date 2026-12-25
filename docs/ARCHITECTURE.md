# System & DevOps Architecture — ResearchLens-AI

This document details the runtime architecture, preserved six-agent LangGraph pipeline, CI/CD workflow, Kubernetes deployment topology, and observability pipeline.

## 1. Layered Application & Infrastructure Architecture

```mermaid
flowchart TB
    subgraph Client["User Layer"]
        B["Web Browser"]
        CLI["CLI Runner (app.cli)"]
    end

    subgraph Edge["Ingress / Reverse Proxy"]
        NGX["Nginx :80 (WebSocket + API Proxy)"]
    end

    subgraph App["Containerized Microservices"]
        FE["Streamlit Frontend :8501 (UID 10001, RO FS)"]
        BE["FastAPI Backend :8000 (UID 10001, RO FS)"]
    end

    subgraph AI["Agentic AI & RAG Layer"]
        LG["LangGraph Pipeline"]
        VS["VectorStore (FAISS IndexFlatIP / NumPy)"]
        LLM["Gemini API (Optional) / Extractive Fallback"]
    end

    subgraph Storage["Persistent Volumes"]
        SQL["SQLite DB (/app/data/research_lens.db)"]
        MD["Markdown Reports (/app/reports/*.md)"]
    end

    subgraph Obs["Observability Stack (monitoring_net)"]
        CAD["cAdvisor (Container CPU/RAM/Status)"]
        NE["node-exporter (Host CPU/RAM)"]
        PROM["Prometheus :9090 (Scrape + 8 Alerts)"]
        GRAF["Grafana :3000 (14-Panel Dashboard)"]
    end

    B --> NGX
    NGX -->|"/" & "/_stcore/stream"| FE
    NGX -->|"/api/*"| BE
    FE -->|"HTTP REST"| BE
    CLI --> LG
    BE --> LG
    LG --> VS
    LG --> LLM
    BE --> SQL
    BE --> MD
    PROM -->|"GET /metrics (10s)"| BE
    PROM -->|"GET /metrics (15s)"| CAD
    PROM -->|"GET /metrics (15s)"| NE
    GRAF --> PROM
```

## 2. Six-Agent LangGraph Orchestration Flow

All six original agents in `research_lens/app/agents/` remain untouched in logic and output contract. `app/graph.py` wraps each step with latency measurement (`research_lens_agent_duration_seconds{agent}`) and structured JSON logs.

```mermaid
flowchart LR
    PDF["Uploaded PDFs"] --> PROC["PDF Processor (PyMuPDF + Chunking)"]
    PROC --> VS["VectorStore Indexing"]
    VS --> A1["1. Extraction Agent"]
    A1 --> A2["2. Summarization Agent"]
    A2 --> A3["3. Ranking Agent"]
    A3 --> A4["4. Comparison Agent"]
    A4 --> A5["5. Gap Detection Agent"]
    A5 --> A6["6. Verification Agent"]
    A6 --> RPT["Markdown Report Builder"]
    RPT --> STORE["SQLite + .md Persistence"]
```

## 3. GitHub Actions CI/CD Pipeline

```mermaid
flowchart LR
    PUSH["git push / PR"] --> LINT["Lint & SAST (ruff, bandit, validate_project.py)"]
    LINT --> TEST["Install deps & pytest (+ coverage)"]
    LINT --> K8S["K8s Manifest Check (kustomize + dry-run)"]
    TEST --> BUILD["Docker Buildx Matrix (backend & frontend)"]
    BUILD --> TRIVY["Trivy Vulnerability Scan"]
    TRIVY --> DH["Push to Docker Hub (main + secrets)"]
    DH --> SMOKE["Docker Compose Smoke Test"]
    SMOKE --> EC2["Automated AWS EC2 Deploy (main + secrets)"]
```

Tagged releases matching `v*.*.*` trigger `.github/workflows/release.yml` to publish semantic-versioned container images to Docker Hub.

## 4. Kubernetes Deployment Topology

- **Namespace:** `research-lens`
- **Backend (`researchlens-backend`):** `replicas: 1`, `strategy: Recreate`, `ReadWriteOnce` PVCs for `/app/data` and `/app/reports`, startup/liveness/readiness probes, non-root `10001`, `readOnlyRootFilesystem: true`, Prometheus scrape annotations.
  - *Design Tradeoff:* SQLite on a `ReadWriteOnce` PVC cannot be safely shared across multiple concurrent writer pods. Scaling the backend horizontally requires migrating persistence to PostgreSQL and shared object storage (e.g., S3/MinIO or `ReadWriteMany` PVC).
- **Frontend (`researchlens-frontend`):** Stateless, `replicas: 2`, `HorizontalPodAutoscaler` (`2..5` replicas at 70% CPU), `PodDisruptionBudget` (`minAvailable: 1`).
- **Ingress:** NGINX Ingress routing `/api/*` → backend and `/*` → frontend with `50m` body size limit and 600s timeouts.
- **NetworkPolicy:** Backend accepts port `8000` only from frontend pods, `ingress-nginx`, and `monitoring` namespaces. Frontend accepts port `8501` only from `ingress-nginx`.

## 5. Prometheus Metric Catalog

| Metric Name | Type | Labels | Purpose |
|---|---|---|---|
| `research_lens_backend_healthy` | Gauge | — | Backend readiness (`1` = healthy storage & API, `0` = degraded) |
| `research_lens_http_requests_total` | Counter | `method`, `path`, `status` | Request volume & error rates (dynamic IDs normalized to `{rid}`) |
| `research_lens_http_request_duration_seconds` | Histogram | `method`, `path` | API endpoint latency distribution |
| `research_lens_analyses_total` | Counter | `status` | Completed pipeline runs (`success` / `error`) |
| `research_lens_analysis_duration_seconds` | Histogram | — | End-to-end 6-agent pipeline duration |
| `research_lens_agent_duration_seconds` | Histogram | `agent` | Individual agent step latency |
| `research_lens_papers_processed_total` | Counter | `status` | Uploaded PDFs (`accepted`, `rejected`, `error`) |
| `research_lens_verification_sentences_total` | Counter | `supported` | Evidence verification outcomes (`true` / `false`) |
| `research_lens_gaps_detected_total` | Counter | — | Cumulative research gaps surfaced |
| `research_lens_active_analyses` | Gauge | — | In-flight multi-agent analysis count |

Infrastructure & container metrics are collected on `monitoring_net` via **cAdvisor** (`container_cpu_usage_seconds_total`, `container_memory_working_set_bytes`, `container_last_seen`) and **node-exporter** (`node_cpu_seconds_total`, `node_memory_MemAvailable_bytes`, `node_memory_MemTotal_bytes`), plus backend process RSS/CPU via Prometheus `ProcessCollector` (`process_resident_memory_bytes`, `process_cpu_seconds_total`). On Kubernetes, `kube-prometheus-stack` replaces Compose's cAdvisor/node-exporter and scrapes `/metrics` via the pod annotations in `k8s/backend-deployment.yaml`.
