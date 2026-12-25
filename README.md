# ResearchLens-AI — DevOps-Based Deployment

**DevOps-Based Deployment of an Intelligent Research Paper Analysis and Summarization System Using Agentic AI.**

This repository wraps the existing **ResearchLens-AI** multi-agent + RAG application ([research_lens/](research_lens/)) in a complete, reproducible DevOps lifecycle—containerization, reverse proxy, persistent storage, observability, CI/CD automation, security hardening, Kubernetes manifests, and optional AWS Terraform IaC—while preserving all six original Agentic AI agents unchanged.

---

## Architecture Overview

```mermaid
flowchart LR
    U[User / Browser] --> N[Nginx Reverse Proxy :80]
    N -->|"/" & "/_stcore/stream"| FE[Streamlit Frontend :8501]
    N -->|"/api/*"| BE[FastAPI Backend :8000]
    FE -->|"REST API"| BE
    BE --> LG[6-Agent LangGraph Pipeline]
    LG --> VS["VectorStore (FAISS / NumPy)"]
    LG --> LLM["Gemini API (optional) / Extractive Fallback"]
    BE --> DB[("SQLite + Markdown Reports Volume")]
    P[Prometheus :9090] -->|"scrape /metrics"| BE
    G[Grafana :3000] --> P
```

### Preserved Six-Agent Pipeline (`research_lens/app/agents/`)
1. **Information Extraction** (`extraction.py`) — title, keywords, objectives, methods, results, limitations.
2. **Summarization** (`summarization.py`) — Gemini LLM summary with offline extractive fallback.
3. **Relevance Ranking** (`ranking.py`) — cosine similarity between project title and paper vectors.
4. **Paper Comparison** (`comparison.py`) — structured side-by-side comparison table.
5. **Research Gap Detection** (`gap_detection.py`) — cosine clustering of limitations scored by recurrence, relevance, and evidence.
6. **Evidence Verification** (`verification.py`) — per-sentence grounding check against retrieved source chunks.

### Production Hardening Added for DevOps
- **Persistence** (`app/storage.py`): SQLite database (`data/research_lens.db`) + UTF-8 markdown reports (`reports/*.md`) surviving container restarts.
- **Deterministic Offline Embeddings** (`app/vector_store.py`): Replaced randomized `hash()` with `hashlib.blake2b`, added optional `FAISS IndexFlatIP`, and configurable `EMBED_BACKEND=auto|sentence-transformers|hash`.
- **Observability** (`app/logging_config.py`, `app/metrics.py`): Structured JSON logs with `X-Request-ID` correlation IDs and Prometheus metrics (`/metrics`), including per-agent latency histograms.
- **Probes & API Hardening** (`app/main.py`): `/health`, `/health/live`, `/health/ready`, `/reports`, `/reports/{rid}`, `DELETE /report/{rid}`, PDF magic-byte validation, size limits, filename sanitization, report-ID path validation, threadpool offloading for CPU-bound analysis, and security response headers.
- **Frontend Reliability** (`frontend/streamlit_app.py`): Sidebar backend status badge, persisted analysis history loader, `session_state` preservation across reruns, and resilient error handling.

---

## Repository Structure

```
.
├── .github/
│   ├── workflows/
│   │   ├── ci-cd.yml          # Lint, Bandit SAST, pytest, Docker Buildx + Trivy, Docker Hub push, Compose smoke test, EC2 deploy, K8s validation
│   │   └── release.yml        # Tag-triggered semver image release to Docker Hub
│   └── dependabot.yml         # Automated pip, Docker, and Actions updates
├── .dockerignore              # Root Docker build-context exclusions
├── .gitattributes             # Consistent LF/CRLF line endings across OSes
├── .gitignore                 # Blocks .env, keys, private PDFs, DBs, generated reports & caches
├── .pre-commit-config.yaml    # Local pre-commit hooks (YAML/JSON/ruff/private-key detection)
├── docker-compose.yml         # Full stack: backend, frontend, nginx, prometheus, grafana (segmented networks)
├── docker-compose.dev.yml     # Hot-reload override for local development
├── Makefile                   # One-word developer & ops targets
├── nginx/nginx.conf           # Reverse proxy (WebSockets for Streamlit, /api/ for FastAPI)
├── monitoring/
│   ├── prometheus/            # Scrape config & alert rules
│   └── grafana/               # Auto-provisioned datasource & ResearchLens-AI dashboard
├── k8s/                       # Kustomize manifests (Namespace, ConfigMap, PVCs, Deployments, Services, Ingress, HPA, PDB, NetworkPolicy)
├── terraform/                 # Optional AWS EC2 + Security Group IaC template
├── scripts/
│   ├── validate_project.py    # Static checker (Python, YAML, JSON, metric cross-references)
│   ├── smoke_test.py          # End-to-end HTTP smoke test with generated sample PDFs
│   ├── deploy.ps1             # Windows PowerShell deployment helper
│   └── deploy.sh              # Linux/macOS deployment & rollback helper
├── docs/
│   ├── ARCHITECTURE.md        # Detailed layered & pipeline diagrams
│   ├── AWS_EC2_DEPLOYMENT.md  # Beginner-friendly AWS EC2 step-by-step deployment guide
│   ├── DEVOPS_REPORT.md       # Academic project report
│   ├── RUNBOOK.md             # Deployment, monitoring, troubleshooting, rollback
│   └── VIVA_QA.md             # Viva examination Q&A guide
└── research_lens/             # Original ResearchLens-AI application (hardened)
    ├── Dockerfile             # Unified multi-stage non-root Dockerfile (targets: backend, frontend)
    ├── .dockerignore          # Build context exclusions
    ├── pyproject.toml         # pytest, ruff, coverage config
    ├── requirements*.txt      # Split lean backend/frontend/ml/dev requirements + full requirements.txt
    ├── app/                   # FastAPI, LangGraph pipeline, 6 agents, RAG store, storage, metrics
    ├── frontend/              # Streamlit UI
    └── tests/                 # Pipeline, agent, core infrastructure, and API tests
```

---

## Quick Start

### 1. Run the Full DevOps Stack with Docker Compose (Recommended)
```bash
docker compose up --build -d
docker compose ps
```
> Default builds use lean backend images (`INSTALL_ML=false`) and `EMBED_BACKEND=hash` for fast, deterministic offline demos without downloading multi-GB PyTorch/CUDA layers.
> To enable neural embeddings inside Docker:
> ```bash
> INSTALL_ML=true EMBED_BACKEND=sentence-transformers docker compose up --build -d
> ```

On Windows PowerShell:
```powershell
.\scripts\deploy.ps1 -Action up
```

#### Service Endpoints
| Service | URL | Purpose |
|---|---|---|
| Unified Proxy (UI) | http://localhost | Streamlit UI via Nginx |
| Unified Proxy (API) | http://localhost/api/health | FastAPI health via Nginx |
| FastAPI Docs | http://localhost:8000/docs | Interactive OpenAPI docs |
| Prometheus Metrics | http://localhost:8000/metrics | Raw Prometheus scrape endpoint |
| Streamlit Direct | http://localhost:8501 | Direct frontend access |
| Prometheus UI | http://localhost:9090 | Metrics & alert rules |
| Grafana Dashboard | http://localhost:3000 | Pre-loaded `ResearchLens-AI Overview` (`admin` / `researchlens`) |

### 2. Verify Deployment with the End-to-End Smoke Test
```bash
python scripts/smoke_test.py --base-url http://127.0.0.1:8000
```

### 3. Run Locally Without Docker
```bash
cd research_lens
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements-backend.txt -r requirements-frontend.txt -r requirements-dev.txt
uvicorn app.main:app --reload            # terminal 1
streamlit run frontend/streamlit_app.py  # terminal 2
```

### 4. Deploy to Kubernetes (kind / Minikube / Cloud)
```bash
# Optional: create secret for Gemini API key (offline extractive mode works without it)
cp k8s/secret.example.yaml k8s/secret.yaml
# edit k8s/secret.yaml, then:
kubectl apply -f k8s/secret.yaml

# Update image names in k8s/*.yaml or build/load local images into kind/minikube, then:
kubectl apply -k k8s
kubectl -n research-lens get pods,svc,ingress,pvc
```

### 5. Push to GitHub & Configure CI/CD Secrets
Create an empty repository on GitHub (do **not** initialize with a README or `.gitignore`), then run:
```bash
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

Optional GitHub Actions repository secrets (**Settings → Secrets and variables → Actions**):
| Secret | Required For | Notes |
|---|---|---|
| `DOCKERHUB_USERNAME` | Docker Hub push & EC2 deploy | Your Docker Hub username |
| `DOCKERHUB_TOKEN` | Docker Hub push (and private pulls) | Docker Hub Access Token (read/write) |
| `EC2_HOST` | Automated AWS EC2 deploy | EC2 public IP or DNS |
| `EC2_USER` | Automated AWS EC2 deploy | e.g., `ubuntu` |
| `EC2_SSH_KEY` | Automated AWS EC2 deploy | Private `.pem` key contents |
| `EC2_APP_DIR` | Optional | Default: `/opt/researchlens/app` |
| `EC2_SSH_PORT` | Optional | Default: `22` |
| `EC2_KNOWN_HOSTS` | Optional | Pinned host key line (recommended over `ssh-keyscan`) |

*(If secrets are not set yet, lint, tests, Docker build, Trivy scan, Compose smoke test, and K8s validation still run, and Docker Hub push / EC2 deploy skip cleanly with a notice.)*

---

## Documentation
- [Architecture & Diagrams](docs/ARCHITECTURE.md)
- [AWS EC2 Deployment Guide (Beginner-Friendly)](docs/AWS_EC2_DEPLOYMENT.md)
- [Academic DevOps Project Report](docs/DEVOPS_REPORT.md)
- [Operations Runbook](docs/RUNBOOK.md)
- [Viva Q&A Guide](docs/VIVA_QA.md)

## Security Notes
- Never commit `.env`, `k8s/secret.yaml`, or `*.tfvars` (all excluded in `.gitignore`).
- Both containers run as non-root UID `10001` with `read_only: true` root filesystems, `cap_drop: [ALL]`, and `no-new-privileges: true`.
- Change `GRAFANA_ADMIN_PASSWORD` before any shared or cloud-exposed deployment.
