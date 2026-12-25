# Testing Results & College Submission Screenshots Checklist

## 1. Honest Testing Results Summary

All checks below were executed on **2026-12-25** (commit `ca041ba` on branch `main`, Windows + Python `3.13.5`).

### A. Verified Locally (Executed & Passed)
| Test Area | Result | Evidence |
|---|---|---|
| **Static DevOps validator** (`scripts/validate_project.py`) | **PASS** | `28` Python files compiled, `23` YAML files parsed, `1` JSON dashboard parsed, `10` Prometheus metric references matched `10` defined `research_lens_*` metrics, `11` Kustomize resources, `7` Compose services, Dockerfile targets (`backend`/`frontend`), and segmented networks verified |
| **Six AI agents & core modules** (`test_pipeline.py`, `test_agents.py`, `test_core_modules.py`) | **PASS (16/16)** | Extraction (word boundaries, abbreviations, boilerplate title skip), summarization (stopwords, head+tail excerpt, mode badge), ranking (sorted), comparison, gap detection (order-independent), verification (`k=2`, polarity mismatch warning), deterministic `blake2b` embeddings, SQLite persistence across restarts, Markdown escaping, JSON logging |
| **PDF generation & text extraction** (`smoke_test.py` + `pypdf`) | **PASS** | Generated PDFs start with `%PDF-` and extract `363` and `330` readable characters (`>= 200` min threshold) |
| **Backend HTTP contracts** (`/health`, `/health/live`, `/health/ready`, `/metrics`, `/reports`, `/report/{rid}`, `DELETE /report/{rid}`) | **PASS (local HTTP)** | Returned `status: "ok"`, `status: "ready"`, `research_lens_backend_healthy 1.0`, `research_lens_analyses_total`, and clean delete round-trip via local Python server backed by real `analyze()` + `ReportStore` |
| **Streamlit ↔ Backend live integration** (`streamlit.testing.v1.AppTest`) | **PASS (0 warnings)** | Verified `Backend online` sidebar badge, loading persisted report from `/reports/{rid}`, rendering all 4 tabs & KPI metrics, and clean re-run after replacing deprecated `use_container_width=True` with `width="stretch"` |
| **Grafana dashboard audit** | **PASS (static)** | `14` panels, unique IDs, `0` grid overlaps, valid `prometheus` datasource UID, fixed Panel 8 PromQL `bool` operator |
| **Prometheus alert rules audit** | **PASS (static)** | `8` valid rules (`alert`, `expr`, `for`, `labels`, `annotations`) |
| **GitHub Actions workflow audit** | **PASS (static)** | `6` jobs in `ci-cd.yml`, `1` job in `release.yml`, push triggers, valid job `needs` graph, zero invalid `secrets.*` inside `if:` |
| **Terraform template audit** | **PASS (static)** | Balanced braces across `main.tf`, `variables.tf`, `outputs.tf`; all `9` variables matched |
| **Git secret & `.gitignore` check** | **PASS** | Zero hardcoded keys/tokens; verified `.env`, `*.pem`, `k8s/secret.yaml`, `*.tfvars`, private PDFs, `.db`, and generated `.md` reports are ignored while `.env.example` and `.gitkeep` stay tracked |

### B. Bugs Caught & Fixed During Testing
1. **Unclosed SQLite connections** (`app/storage.py`): Fixed with `@contextmanager` closing every connection (eliminated Windows `WinError 32` locks & Linux FD leaks).
2. **Randomized `hash()` embeddings** (`app/vector_store.py`): Replaced with deterministic `hashlib.blake2b`.
3. **Agent 1 substring false positives** (`app/agents/extraction.py`): Fixed `"black-box"`/`"claim"` matching via word-boundary regexes + protected `et al.`/`Fig.` abbreviations.
4. **Order-dependent gap clustering** (`app/agents/gap_detection.py`): Sorted limitation items deterministically prior to clustering.
5. **Streamlit deprecation warning** (`frontend/streamlit_app.py`): Replaced `use_container_width=True` with `width="stretch"` (0 warnings on re-test).
6. **Grafana Container Status PromQL bug** (`research-lens-dashboard.json` Panel 8): Fixed `< 60` filter to `< bool 60` so stale containers emit `0` (`STALE/DOWN`) instead of disappearing.

### C. Pending Live External Execution (Not Installed / Not Run Here)
| Item | Why Pending | Command to Execute |
|---|---|---|
| `tests/test_api.py` (FastAPI `TestClient` + PyMuPDF) | `fastapi`, `httpx`, `pymupdf` not installed in local global Python | Runs automatically in GitHub Actions `test` job or inside a `.venv` |
| `docker compose up --build -d` (7 containers) | Docker Desktop not installed locally | Install Docker Desktop, then run `docker compose up --build -d` |
| Live Prometheus/Grafana UI scraping | Depends on Docker / EC2 stack running | Open `http://localhost:9090/targets` and `http://localhost:3000` |
| GitHub Actions CI/CD green run | No GitHub remote pushed yet; secrets not configured | Push `main` to GitHub and open the **Actions** tab |
| AWS EC2 public deployment | No `aws` CLI / `terraform` / AWS credentials here | Follow [docs/AWS_EC2_DEPLOYMENT.md](AWS_EC2_DEPLOYMENT.md) |

---

## 2. College Submission Screenshots Checklist

Capture these screenshots in order for your project report / PowerPoint presentation / viva demo:

- [ ] **1. Repository Structure on GitHub** — Clean root folder tree showing `.github/`, `docs/`, `k8s/`, `monitoring/`, `nginx/`, `research_lens/`, `scripts/`, `terraform/`, `docker-compose.yml`, `README.md`, and `.gitignore` (no `.env` or PDFs visible!).
- [ ] **2. GitHub Secrets Configuration (Masked)** — *Settings → Secrets and variables → Actions* showing secret **names** only (`DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`).
- [ ] **3. GitHub Actions CI/CD Pipeline (All Green)** — Completed workflow run graph showing `Lint, SAST & Manifest Validation`, `Install Dependencies & Run pytest`, `Docker Build, Scan & Push`, `Compose Smoke Test`, `Kubernetes Manifest Validation`, and `Deploy to AWS EC2`.
- [ ] **4. Docker Hub Repositories** — Both `researchlens-backend` and `researchlens-frontend` images with `latest` and `sha-...` tags pushed by CI.
- [ ] **5. `docker compose ps` Output** — Terminal showing all 7 containers (`backend`, `frontend`, `nginx`, `cadvisor`, `node-exporter`, `prometheus`, `grafana`) `Up` / `healthy`.
- [ ] **6. FastAPI Swagger Docs & Health Endpoint** — Browser showing `http://localhost:8000/docs` and JSON response from `/health` (`"status": "ok"`).
- [ ] **7. Streamlit UI — Upload & Sidebar Status** — `http://localhost` showing green `Backend online` badge, project title entered, and 2–5 research PDFs uploaded.
- [ ] **8. Streamlit Results — Ranking & Summaries Tabs** — Ranked relevance table, mode badge (`gemini`/`extractive`), keywords, `✅`/`⚠️` evidence checks, and expandable **Extracted research details**.
- [ ] **9. Streamlit Results — Comparison & Research Gaps Tabs** — Side-by-side comparison table, clustered research gaps with evidence quotes, **Pipeline timings (ms)**, and **Download report (.md)** button.
- [ ] **10. Downloaded Markdown Literature Survey Report** — Preview of `literature_survey_<id>.md` opened in VS Code or browser Markdown viewer.
- [ ] **11. Smoke Test Terminal Output** — `python scripts/smoke_test.py` showing `[ok]` for `/health/ready`, `/health`, `/metrics`, `/analyze`, `/report/{id}`, and `DELETE`.
- [ ] **12. AWS EC2 Console & Security Group** — Running Ubuntu 24.04 EC2 instance with public IPv4 + Security Group rules (`80` public, `22` restricted to My IP).
- [ ] **13. Live App Accessed via EC2 Public IP** — Browser address bar showing `http://<EC2_PUBLIC_IP>` running Streamlit cleanly.
- [ ] **14. Prometheus Targets & Alerts** — `http://localhost:9090/targets` showing all 4 targets `UP` and `http://localhost:9090/alerts` showing the 8 loaded alert rules.
- [ ] **15. Grafana Dashboard (`ResearchLens-AI Overview`)** — Full dashboard capture showing Availability `UP`, Backend Health `HEALTHY`, Active Containers, Host/Container CPU & Memory, Container Status table, HTTP request rate, per-agent p95 latency, and Verification pie chart.
- [ ] **16. *(Optional Bonus)* Kubernetes `kubectl get all -n research-lens`** — Running pods, services, PVCs, HPA, and Ingress rendered on `kind`/`Minikube`.
