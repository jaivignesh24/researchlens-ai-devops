# ResearchLens-AI
Intelligent Research Paper Analysis and Summarization System (multi-agent + RAG).

> **DevOps Deployment:** Full Docker Compose, Nginx, Prometheus/Grafana monitoring, Kubernetes (Kustomize), GitHub Actions CI/CD, Terraform IaC, and academic documentation live at the repository root (`../README.md`).

## Structure
```
research_lens/
├── app/
│   ├── config.py          settings (env vars, thresholds, persistence paths)
│   ├── logging_config.py  structured JSON logs with request correlation IDs
│   ├── metrics.py         Prometheus metrics registry
│   ├── storage.py         SQLite + UTF-8 markdown persistence
│   ├── llm.py             Gemini wrapper (optional; extractive fallback)
│   ├── pdf_processor.py   Layer 3: PDF -> text -> chunks + upload validation
│   ├── vector_store.py    Layer 5: embeddings + FAISS/NumPy similarity search
│   ├── state.py           shared LangGraph state
│   ├── agents/            Layer 4: the six original agents (preserved intact)
│   │   ├── extraction.py      1 Information Extraction
│   │   ├── summarization.py   2 Summarization
│   │   ├── ranking.py         3 Relevance Ranking
│   │   ├── comparison.py      4 Paper Comparison
│   │   ├── gap_detection.py   5 Research Gap Detection
│   │   └── verification.py    6 Evidence Verification
│   ├── graph.py           LangGraph pipeline (with per-agent timing metrics)
│   ├── report.py          Layer 6: markdown report (pipe/newline safe)
│   ├── main.py            Layer 2: FastAPI (probes, /metrics, /reports, /analyze)
│   └── cli.py             command-line runner (supports --output)
├── frontend/streamlit_app.py   Layer 1: UI (with status badge & persisted history)
├── tests/                 pipeline, agent, infrastructure, and API tests
├── Dockerfile             unified multi-stage non-root Dockerfile (targets: backend, frontend)
├── .dockerignore          build context exclusions
├── pyproject.toml         pytest, ruff, and coverage configuration
├── requirements*.txt      full and split lean dependency manifests
└── .env.example
```

## Run Locally
```bash
python -m venv .venv
source .venv/bin/activate                 # Windows: .venv\Scripts\activate
pip install -r requirements-backend.txt -r requirements-frontend.txt -r requirements-dev.txt
cp .env.example .env                      # optional: add GEMINI_API_KEY
uvicorn app.main:app --reload             # terminal 1
streamlit run frontend/streamlit_app.py   # terminal 2
pytest -q                                 # tests
```
Without a Gemini key, summaries are extractive. Without `sentence-transformers` (or when `EMBED_BACKEND=hash`), a deterministic `blake2b` hashed bag-of-words embedding is used so the pipeline runs offline reproducibly across container restarts.

## Remaining Research Scope
OCR for scanned PDFs, PostgreSQL migration for multi-replica backend scaling, NetworkX knowledge graph visualization, and evaluation on an annotated benchmark paper set.
