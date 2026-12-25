# Viva Q&A Guide — ResearchLens-AI DevOps Project

**Q1. Did you rewrite the Agentic AI application to make it a DevOps project?**  
No. All six original agents in `research_lens/app/agents/` (extraction, summarization, ranking, comparison, gap detection, verification) and the LangGraph orchestration remain intact. We added DevOps engineering around the existing application and fixed concrete production reliability bugs (persistence, deterministic hashing, UTF-8 encoding, upload validation, observability).

**Q2. Why do you build separate `backend` and `frontend` images using multi-stage targets in one `Dockerfile`?**  
It gives microservice separation with zero Dockerfile duplication: both stages share the `python:3.12-slim` base, the Streamlit frontend only installs `streamlit` and `requests`, and the backend installs PyMuPDF, FAISS, LangGraph, and NumPy. Independent images reduce image size, attack surface, rebuild times, and allow the stateless frontend to scale independently (e.g., HPA `2–5` replicas in Kubernetes).

**Q3. Why is `INSTALL_ML=false` the default in `research_lens/Dockerfile`?**  
`sentence-transformers` pulls large PyTorch wheels (and CUDA libraries if using default PyPI), inflating build time and disk usage. Setting `INSTALL_ML=false` by default gives a fast, reproducible image using deterministic `blake2b` hash embeddings, while `--build-arg INSTALL_ML=true` installs CPU-only PyTorch and `sentence-transformers` when needed.

**Q4. Why did you replace Python's built-in `hash()` in `vector_store.py`?**  
Python randomizes `hash()` across interpreter runs (`PYTHONHASHSEED`). In containerized environments where pods restart or scale, the same paper text would produce different fallback embedding vectors. Using `hashlib.blake2b` guarantees deterministic vectors everywhere.

**Q5. Why does `backend-deployment.yaml` keep `replicas: 1` with `strategy: Recreate`?**  
The backend persists analysis history in SQLite on a `ReadWriteOnce` PersistentVolumeClaim. Running two replicas concurrently could cause SQLite locking or PVC Multi-Attach failures. We explicitly documented this and kept HPA on the stateless frontend, noting PostgreSQL + shared object storage as the next step for multi-replica backend scaling.

**Q6. What is the difference between `/health/live` and `/health/ready`?**  
- `/health/live` (liveness probe) confirms the FastAPI process is alive; if it fails, Kubernetes restarts the pod.
- `/health/ready` (readiness probe) verifies SQLite connectivity and write access to `REPORT_DIR`; if it fails, Kubernetes stops routing traffic until storage recovers without needlessly restarting the pod.

**Q7. How do you prevent Prometheus metric cardinality explosion?**  
In `app/main.py`, the middleware normalizes dynamic paths such as `/report/a1b2c3d4` and `/reports/a1b2c3d4` into `/report/{rid}` and `/reports/{rid}` before recording the `path` label.

**Q8. Why does Nginx need special config for Streamlit?**  
Streamlit communicates UI updates over a persistent WebSocket at `/_stcore/stream`. Without `Upgrade`, `Connection "upgrade"`, and extended `proxy_read_timeout`, the UI stalls on "Connecting...".

**Q9. What security practices are built into the pipeline and containers?**  
Non-root UID `10001`, read-only root filesystems, dropped Linux capabilities (`ALL`), `no-new-privileges`, seccomp `RuntimeDefault`, PDF magic-byte and size checks, filename and report-ID sanitization, security headers, restricted `/api/metrics`, Bandit SAST, Trivy image scanning, Dependabot, and gitignored secrets.

**Q10. How do you test the whole system after deployment?**  
`scripts/smoke_test.py` waits for `/health/ready`, checks `/health` and `/metrics`, dynamically generates two valid PDFs in memory, submits them to `POST /analyze`, checks ranking/report creation, fetches `GET /report/{id}`, and deletes the test record.
