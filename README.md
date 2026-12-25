# ResearchLens-AI — DevOps-Based Deployment

**DevOps-Based Deployment of an Intelligent Research Paper Analysis and Summarization System Using Agentic AI.**

This repository wraps the existing **ResearchLens-AI** multi-agent + RAG application ([research_lens/](research_lens/)) in a complete DevOps lifecycle—unified multi-stage Dockerization, segmented container networking, Nginx reverse proxy, durable SQLite + Markdown storage, GitHub Actions CI/CD to **Docker Hub** and **AWS EC2**, Prometheus + Grafana + cAdvisor + node-exporter monitoring, Kubernetes (Kustomize) manifests, and optional AWS Terraform IaC—while preserving all six original Agentic AI agents.

---

## DevOps Architecture Diagram

```mermaid
flowchart LR
    U[User / Browser] --> N["Nginx Reverse Proxy :80"]
    subgraph edge_net["Docker Network: edge_net"]
        N -->|"/" & "/_stcore/stream"| FE["Streamlit Frontend :8501"]
        N -->|"/api/*"| BE["FastAPI Backend :8000"]
        FE -->|"REST API"| BE
    end

    BE --> LG["6-Agent LangGraph Pipeline"]
    LG --> VS["VectorStore (FAISS / NumPy + blake2b)"]
    LG --> LLM["Gemini API (optional) / Extractive Fallback"]
    BE --> DB[("SQLite + Markdown Volumes")]

    subgraph monitoring_net["Docker Network: monitoring_net"]
        P["Prometheus :9090"] -->|"GET /metrics (10s)"| BE
        P -->|"GET /metrics (15s)"| CAD["cAdvisor (containers)"]
        P -->|"GET /metrics (15s)"| NE["node-exporter (host)"]
        G["Grafana :3000 (14 panels)"] --> P
    end
```

### Preserved Six-Agent Pipeline (`research_lens/app/agents/`)
1. **Information Extraction** (`extraction.py`) — title, keywords, objectives, methods, results, limitations (word-boundary matching & abbreviation-safe splitting).
2. **Summarization** (`summarization.py`) — optional Gemini summary (head + tail context) with stopword-filtered extractive fallback and `summary_sources` tracking.
3. **Relevance Ranking** (`ranking.py`) — cosine similarity between project title and paper vectors.
4. **Paper Comparison** (`comparison.py`) — structured side-by-side table.
5. **Research Gap Detection** (`gap_detection.py`) — deterministic, order-independent cosine clustering of limitations.
6. **Evidence Verification** (`verification.py`) — multi-chunk (`k=2`) grounding check with negation/polarity conflict warnings.

---

## Repository Structure

```
.
├── .github/
│   ├── workflows/
│   │   ├── ci-cd.yml          # Lint, Bandit SAST, pytest, Docker Hub push, Compose smoke test, EC2 deploy, K8s validation
│   │   └── release.yml        # Tag-triggered semver image release to Docker Hub
│   └── dependabot.yml         # Automated pip, Docker, and Actions updates
├── .dockerignore              # Root Docker build-context exclusions
├── .gitattributes             # Consistent LF/CRLF line endings across OSes
├── .gitignore                 # Blocks .env, keys, private PDFs, DBs, generated reports & caches
├── .pre-commit-config.yaml    # Local pre-commit hooks (YAML/JSON/ruff/private-key detection)
├── docker-compose.yml         # 7-service stack (edge_net + monitoring_net)
├── docker-compose.dev.yml     # Hot-reload override for local development
├── Makefile                   # One-word developer & ops targets
├── nginx/nginx.conf           # Reverse proxy (WebSockets for Streamlit, /api/ for FastAPI)
├── monitoring/
│   ├── prometheus/            # Scrape config (4 jobs) & alert rules (8 rules)
│   └── grafana/               # Auto-provisioned datasource & 14-panel dashboard
├── k8s/                       # Kustomize manifests (Namespace, ConfigMap, PVCs, Deployments, Services, Ingress, HPA, PDB, NetworkPolicy)
├── terraform/                 # AWS EC2 + Security Group IaC template (IMDSv2 + Docker Hub support)
├── scripts/
│   ├── validate_project.py    # Static checker (Python, YAML, JSON, metric refs, Compose targets & networks)
│   ├── smoke_test.py          # End-to-end HTTP smoke test with generated sample PDFs
│   ├── ec2_setup.sh           # Ubuntu EC2 first-time Docker + secure .env bootstrap
│   ├── deploy.ps1             # Windows PowerShell helper
│   └── deploy.sh              # Linux/macOS helper & image-tag rollback
├── docs/
│   ├── ARCHITECTURE.md            # Layered, 6-agent, CI/CD & K8s diagrams
│   ├── AWS_EC2_DEPLOYMENT.md      # Beginner-friendly AWS EC2 step-by-step guide
│   ├── MONITORING_GUIDE.md        # Prometheus, cAdvisor, node-exporter & Grafana guide
│   ├── TESTING_AND_SUBMISSION.md  # Exact Phase 8 test results + college screenshots checklist
│   ├── DEVOPS_REPORT.md           # Academic project report
│   ├── RUNBOOK.md                 # Operations, troubleshooting & rollback
│   └── VIVA_QA.md                 # Viva examination Q&A guide
└── research_lens/             # Original ResearchLens-AI application (hardened)
    ├── Dockerfile             # Unified multi-stage non-root Dockerfile (targets: backend, frontend)
    ├── .dockerignore          # App build context exclusions
    ├── pyproject.toml         # pytest, ruff, coverage config
    ├── requirements*.txt      # Full + split lean backend/frontend/ml/dev dependencies
    ├── app/                   # FastAPI, LangGraph pipeline, 6 agents, RAG store, storage, metrics
    ├── frontend/              # Streamlit UI
    └── tests/                 # Pipeline, agent, core infrastructure, and API tests
```

---

## Docker Setup Instructions

```bash
# Build & start all 7 services (backend, frontend, nginx, cadvisor, node-exporter, prometheus, grafana)
docker compose up --build -d

# Check container health
docker compose ps

# Run end-to-end smoke test against the running backend
python scripts/smoke_test.py --base-url http://127.0.0.1:8000
```
On Windows PowerShell:
```powershell
.\scripts\deploy.ps1 -Action up
```
> Default builds use `INSTALL_ML=false` and `EMBED_BACKEND=hash` for fast, deterministic offline demos without downloading multi-GB PyTorch/CUDA layers. To enable neural embeddings inside Docker:
> ```bash
> INSTALL_ML=true EMBED_BACKEND=sentence-transformers docker compose up --build -d
> ```

### Service Endpoints (Local)
| Service | URL | Purpose |
|---|---|---|
| Unified Proxy (UI) | http://localhost | Streamlit UI via Nginx |
| Unified Proxy (API) | http://localhost/api/health | FastAPI health via Nginx |
| FastAPI Docs | http://localhost:8000/docs | Interactive OpenAPI docs |
| Prometheus Metrics | http://localhost:8000/metrics | Raw Prometheus exposition endpoint |
| Streamlit Direct | http://localhost:8501 | Direct frontend access |
| Prometheus UI | http://localhost:9090 | Scrape targets & 8 alert rules |
| Grafana Dashboard | http://localhost:3000 | `ResearchLens-AI Overview` (`admin` / `researchlens`) |

---

## GitHub Setup Instructions

1. Create a new **empty** repository on GitHub (do **not** initialize with README or `.gitignore`).
2. Confirm your local branch is clean (`git status` shows no `.env`, `.pem`, PDFs, or `.db` files).
3. Connect and push:
   ```bash
   git remote add origin https://github.com/jaivignesh24/<your-repo-name>.git
   git push -u origin main
   ```
4. Configure optional secrets in **Settings → Secrets and variables → Actions**:
   | Secret | Required For | Notes |
   |---|---|---|
   | `DOCKERHUB_USERNAME` | Docker Hub push & EC2 deploy | Your Docker Hub username |
   | `DOCKERHUB_TOKEN` | Docker Hub push (and private pulls) | Docker Hub Access Token |
   | `EC2_HOST` | Automated AWS EC2 deploy | EC2 public IPv4 or DNS |
   | `EC2_USER` | Automated AWS EC2 deploy | `ubuntu` |
   | `EC2_SSH_KEY` | Automated AWS EC2 deploy | Full contents of `.pem` key |
   | `EC2_APP_DIR` | Optional | Default: `/opt/researchlens/app` |
   | `EC2_SSH_PORT` | Optional | Default: `22` |
   | `EC2_KNOWN_HOSTS` | Optional | Pinned host key line (recommended) |

   *(If secrets are not yet configured, lint, tests, Docker build, Trivy scan, Compose smoke test, and K8s validation still run, and Docker Hub push / EC2 deploy skip cleanly with a notice.)*

---

## Run Locally Without Docker
```bash
cd research_lens
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements-backend.txt -r requirements-frontend.txt -r requirements-dev.txt
uvicorn app.main:app --reload            # terminal 1
streamlit run frontend/streamlit_app.py  # terminal 2
pytest -q                                # tests
```

## Documentation Index
- [Architecture & CI/CD Diagrams](docs/ARCHITECTURE.md)
- [AWS EC2 Deployment Guide (Beginner-Friendly)](docs/AWS_EC2_DEPLOYMENT.md)
- [Monitoring Setup Guide (Prometheus & Grafana)](docs/MONITORING_GUIDE.md)
- [Testing Results & College Screenshots Checklist](docs/TESTING_AND_SUBMISSION.md)
- [Academic DevOps Project Report](docs/DEVOPS_REPORT.md)
- [Operations Runbook](docs/RUNBOOK.md)
- [Viva Q&A Guide](docs/VIVA_QA.md)

## Testing Snapshot
- **Verified locally (Python 3.13.5):** 16/16 unit/agent/core tests, PDF generation & `pypdf` extraction, local HTTP health/metrics/report/DELETE contracts, live Streamlit ↔ backend `AppTest` integration (0 deprecation warnings), `scripts/validate_project.py` (28 Python, 23 YAML, 1 JSON, 10 metrics, 11 Kustomize resources, 7 Compose services), Grafana 14-panel overlap check, and 8 alert rules.
- **Pending live external runtimes:** Docker Compose containers, GitHub Actions cloud run, and AWS EC2 deployment (see [docs/TESTING_AND_SUBMISSION.md](docs/TESTING_AND_SUBMISSION.md)).

## Security Notes
- Never commit `.env`, `*.pem`, `k8s/secret.yaml`, or `*.tfvars` (all excluded in `.gitignore`).
- Both application containers run as non-root UID `10001` with `read_only: true`, `cap_drop: [ALL]`, and `no-new-privileges: true`.
- Change `GRAFANA_ADMIN_PASSWORD` before any internet-facing deployment.
