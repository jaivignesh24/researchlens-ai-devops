# Project Report: DevOps-Based Deployment of ResearchLens-AI

**Title:** DevOps-Based Deployment of an Intelligent Research Paper Analysis and Summarization System Using Agentic AI  
**Application:** ResearchLens-AI (existing multi-agent + RAG system preserved)

---

## 1. Abstract
ResearchLens-AI automates literature surveys by running six cooperating agents—Information Extraction, Summarization, Relevance Ranking, Paper Comparison, Research Gap Detection, and Evidence Verification—over uploaded research PDFs using Retrieval-Augmented Generation (RAG) and LangGraph. Prior to this work, the application ran only as manually started local scripts with in-memory state, non-deterministic fallback hashing, no containerization, no automated testing pipeline, and no observability. This project transforms ResearchLens-AI into a production-structured DevOps system incorporating reproducible containers, reverse proxying, durable storage, CI/CD with static security scanning, Kubernetes manifests, Prometheus/Grafana observability, and optional Terraform Infrastructure as Code.

## 2. Problem Statement
Manual deployment of Agentic AI systems introduces recurring engineering risks:
1. **Environment drift:** Heavy ML dependencies (`sentence-transformers`, PyTorch, FAISS, PyMuPDF) behave differently across developer machines.
2. **State loss on restart:** In-memory result dictionaries lose generated surveys whenever a process restarts.
3. **Non-deterministic behavior:** Python's salted built-in `hash()` alters fallback embeddings across restarts and container replicas.
4. **Lack of visibility:** Long-running multi-agent workflows lack per-agent timing, error counters, structured logs, or health probes.
5. **Security & operational gaps:** Unvalidated uploads, missing non-root container enforcement, missing CI checks, and unautomated deployments.

## 3. Objectives
- Preserve all six original Agentic AI agents and their analysis pipeline without replacing the core application.
- Containerize backend and frontend services independently using hardened, multi-stage Docker images.
- Orchestrate local deployment with Docker Compose, Nginx reverse proxy, persistent volumes, and Prometheus/Grafana monitoring.
- Automate linting, security scanning, testing, container builds, image scanning, smoke testing, and manifest validation in GitHub Actions.
- Provide Kubernetes (Kustomize) manifests and a Terraform AWS EC2 template for cluster and cloud deployment.

## 4. Existing System Audit & Targeted Hardening
Inspection of `research_lens/` revealed concrete production issues that were resolved without altering the six agent algorithms:

| Issue Found | Location | Fix Implemented |
|---|---|---|
| In-memory `RESULTS` lost on restart | `app/main.py` | Added SQLite + UTF-8 markdown `ReportStore` (`app/storage.py`) |
| `hash()` randomized per process | `app/vector_store.py` | Replaced with deterministic `hashlib.blake2b` bucketing |
| `faiss` declared but unused | `app/vector_store.py` | Added optional `faiss.IndexFlatIP` with exact NumPy fallback |
| Repeated slow import failure when ML package missing | `app/vector_store.py` | Cached `_encoder_failed` flag + `EMBED_BACKEND` env switch |
| Missing `encoding="utf-8"` writing `.md` reports | `app/main.py` | Enforced UTF-8 reads/writes across storage & CLI |
| Windows path bug (`split("/")`) | `app/pdf_processor.py` | Switched to cross-platform `sanitize_filename()` |
| Missing upload guardrails | `app/main.py` | Added PDF magic-byte check (`%PDF-`), max MB cap, filename & report-ID sanitization |
| Unescaped `|` / newlines in Markdown tables | `app/report.py` | Added `_cell()` escaping helper |
| Synchronous pipeline blocking FastAPI event loop | `app/main.py` | Executed PDF parsing and `analyze()` via `run_in_threadpool` |
| Streamlit cleared report on download rerun | `frontend/streamlit_app.py` | Persisted active report in `st.session_state` and added sidebar history |
| No observability or probes | `app/main.py`, `app/graph.py` | Added JSON logging, `X-Request-ID`, `/health/live`, `/health/ready`, `/metrics` |

## 5. DevOps Lifecycle Implementation (8 Phases)

1. **Plan & Version Control:** Standardized repository layout, `.gitignore`, `.gitattributes` (enforcing LF endings for shell/YAML/Dockerfiles across Windows & Linux), `.pre-commit-config.yaml`, and Dependabot config.
2. **Code & Modular Packaging:** Split monolithic dependencies into lean `requirements-backend.txt`, `requirements-frontend.txt`, optional `requirements-ml.txt` (CPU PyTorch index), and `requirements-dev.txt`, while preserving `requirements.txt`.
3. **Build (Containerization):** A unified multi-stage [Dockerfile](../research_lens/Dockerfile) (`python:3.12-slim`) producing separate lean `backend` and `frontend` images with virtual environment isolation, non-root user (`10001`), `libgomp1` for `faiss-cpu`, `HEALTHCHECK` directives, segmented Compose bridge networks (`edge_net` and `monitoring_net`), and optional `INSTALL_ML=true` build arg to avoid multi-GB CUDA downloads by default.
4. **Test & Quality Gates:** Expanded test suite covering all six agents (`test_agents.py`), infrastructure modules (`test_core_modules.py`), full pipeline (`test_pipeline.py`), and FastAPI integration tests (`test_api.py`). Added `scripts/validate_project.py` (Python compile, YAML/JSON parse, Kustomize/Compose path check, and Prometheus metric cross-reference verification) and `scripts/smoke_test.py`.
5. **Continuous Integration / Delivery:** `.github/workflows/ci-cd.yml` runs Ruff, Bandit SAST, static validation, `pytest --cov`, Kustomize client dry-run, Docker Buildx matrix builds with GitHub Actions cache, Trivy container scans, Docker Hub publishing (when secrets are set on `main`), a live Docker Compose smoke test, and automated SSH deployment to AWS EC2 (when EC2 secrets are set). `.github/workflows/release.yml` publishes semver tags (`v*.*.*`) to Docker Hub.
6. **Deploy (Orchestration & IaC):**
   - Local stack via `docker-compose.yml` (+ `docker-compose.dev.yml` override) behind Nginx (`nginx/nginx.conf`) with WebSocket support for Streamlit and upload limits.
   - Kubernetes via Kustomize (`k8s/`) including Namespace, ConfigMap, secret template, PVCs, Deployments, Services, Ingress, HPA (stateless frontend), PDB, and NetworkPolicies.
   - Optional AWS EC2 + Security Group Terraform template (`terraform/`) with IMDSv2 enforcement and encrypted root volume.
7. **Operate & Maintain:** `Makefile`, PowerShell (`scripts/deploy.ps1`), and Bash (`scripts/deploy.sh` including image-tag rollback) scripts plus `docs/RUNBOOK.md`.
8. **Monitor & Alert:** Prometheus (`monitoring/prometheus/prometheus.yml` and `alerts.yml`) scrapes `backend:8000/metrics`, `cadvisor:8080/metrics`, and `node-exporter:9100/metrics` and evaluates 8 alert rules; Grafana (`monitoring/grafana/`) auto-provisions the datasource and a 14-panel `ResearchLens-AI Overview` dashboard covering availability, backend health, container status, host/container CPU & memory, process RSS, HTTP rate, per-agent p95 latency, and verification ratios.

## 6. Security Controls (DevSecOps)
- No secrets committed; `k8s/secret.example.yaml` and `.env.example` contain placeholders only; EC2 `.env` is enforced at mode `600`.
- Non-root UID `10001`, `read_only` root filesystems, `cap_drop: [ALL]`, `no-new-privileges: true`, segmented Docker networks (`edge_net` / `monitoring_net`), and seccomp `RuntimeDefault` in Kubernetes.
- Static analysis (`bandit`) in CI, container vulnerability scanning (`trivy-action`), and weekly Dependabot updates.
- Nginx restricts `/api/metrics` to RFC1918/loopback CIDRs; AWS Security Group exposes only port `80` publicly (and `22`/`3000` to admin IP); Kubernetes `NetworkPolicy` enforces least-privilege ingress.
- Strict request guardrails: PDF header check, size cap, SHA-256 duplicate deduplication, path-traversal prevention, and security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).

## 7. Verification Scope & Honest Status
See [docs/TESTING_AND_SUBMISSION.md](TESTING_AND_SUBMISSION.md) for the full Phase 8 test matrix and college screenshots checklist:
- **Verified locally (Python 3.13.5):** Static validation (`scripts/validate_project.py`), 16/16 unit/agent/core tests, PDF generation & `pypdf` extraction, local HTTP health/metrics/report/DELETE contracts, live Streamlit ↔ backend `AppTest` integration (0 deprecation warnings), Grafana 14-panel overlap/UID audit, 8 alert rules, and Terraform brace/variable audit.
- **Requires Docker / GitHub Actions / AWS / Kubernetes runtime:** Building `research_lens/Dockerfile` (`backend` and `frontend` targets), running the 7-container `docker compose up --build -d` stack, executing `tests/test_api.py` (`fastapi`/`httpx`/`pymupdf`), live Prometheus/Grafana scraping, GitHub Actions CI/CD push to Docker Hub, AWS EC2 deployment ([docs/AWS_EC2_DEPLOYMENT.md](AWS_EC2_DEPLOYMENT.md)), and `kubectl apply -k k8s`.

## 8. Limitations & Future Scope
- **Multi-replica backend persistence:** SQLite on `ReadWriteOnce` PVC limits the backend Deployment to 1 replica (`strategy: Recreate`). Migrating to PostgreSQL and S3-compatible object storage enables horizontal backend scaling via HPA.
- **Scanned PDFs:** OCR (e.g., Tesseract) is not yet integrated for image-only PDFs.
- **Semantic embedding defaults:** Default containers use deterministic hash embeddings for fast offline builds; production ML deployments should build with `INSTALL_ML=true` and `EMBED_BACKEND=sentence-transformers`.
- **TLS & Secrets Management:** Add cert-manager/Let's Encrypt TLS termination and external secrets management (e.g., AWS Secrets Manager or Vault) for public cloud deployments.
- **Evaluation:** Benchmark summarization and gap detection quality on an annotated multi-paper dataset.
