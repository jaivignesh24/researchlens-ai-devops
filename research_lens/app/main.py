"""Layer 2: Application layer. FastAPI: upload PDFs + project title -> analysis JSON + report."""
import hashlib
import logging
import os
import re
import tempfile
import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response
from starlette.concurrency import run_in_threadpool

from . import config
from .graph import analyze
from .llm import llm_mode
from .logging_config import configure_logging, request_id_var
from .metrics import (
    BACKEND_HEALTHY,
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_TOTAL,
    PAPERS_PROCESSED_TOTAL,
    metrics_available,
    render_metrics,
)
from .pdf_processor import is_pdf_bytes, paper_from_pdf, sanitize_filename
from .storage import ReportStore, is_valid_report_id
from .vector_store import active_embedding_backend

configure_logging()
logger = logging.getLogger("research_lens.api")

_START_TIME = time.monotonic()
_MAX_FILE_BYTES = config.MAX_FILE_SIZE_MB * 1024 * 1024
_REPORT_ID_PATH_RE = re.compile(r"^(/reports?)/[a-f0-9]+$")

store = ReportStore()
RESULTS: dict[str, dict] = {}  # kept empty (SQLite is source of truth) for backward import compat

app = FastAPI(
    title=config.APP_NAME,
    version=config.APP_VERSION,
    description="Intelligent Research Paper Analysis and Summarization System (multi-agent + RAG).",
)

if config.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID"],
    )


def _metric_path(path: str) -> str:
    """Collapse dynamic report IDs so Prometheus label cardinality stays bounded."""
    match = _REPORT_ID_PATH_RE.match(path)
    if match:
        return f"{match.group(1)}/{{rid}}"
    return path


@app.middleware("http")
async def observability_and_security_middleware(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    token = request_id_var.set(rid)
    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response
    finally:
        duration = time.perf_counter() - start
        path_label = _metric_path(request.url.path)
        HTTP_REQUESTS_TOTAL.labels(method=request.method, path=path_label, status=str(status_code)).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(method=request.method, path=path_label).observe(duration)
        if request.url.path != "/metrics":
            logger.info(
                "http_request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": status_code,
                    "duration_ms": round(duration * 1000, 2),
                },
            )
        request_id_var.reset(token)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": config.APP_NAME,
        "version": config.APP_VERSION,
        "environment": config.APP_ENV,
        "llm_mode": llm_mode(),
        "embedding_backend": active_embedding_backend(),
        "max_upload_files": config.MAX_UPLOAD_FILES,
        "metrics_enabled": config.ENABLE_METRICS and metrics_available(),
        "uptime_seconds": round(time.monotonic() - _START_TIME, 2),
    }


@app.get("/health/live")
def liveness():
    return {"status": "alive"}


@app.get("/health/ready")
def readiness():
    storage_ok, detail = store.healthcheck()
    BACKEND_HEALTHY.set(1 if storage_ok else 0)
    if not storage_ok:
        raise HTTPException(503, {"status": "not_ready", "storage": detail})
    return {"status": "ready", "storage": "ok"}


@app.get("/metrics")
def metrics():
    if not config.ENABLE_METRICS:
        raise HTTPException(404, "Metrics endpoint disabled")
    storage_ok, _ = store.healthcheck()
    BACKEND_HEALTHY.set(1 if storage_ok else 0)
    payload, content_type = render_metrics()
    return Response(content=payload, media_type=content_type)


@app.post("/analyze")
async def analyze_papers(project_title: str = Form(...), files: list[UploadFile] = File(...)):
    title = project_title.strip()
    if not title:
        raise HTTPException(400, "Project title must not be empty.")
    if not 1 <= len(files) <= config.MAX_UPLOAD_FILES:
        raise HTTPException(400, f"Upload between 1 and {config.MAX_UPLOAD_FILES} PDF files.")

    papers, errors = [], []
    seen_file_hashes: dict[str, str] = {}
    seen_text_hashes: dict[str, str] = {}
    for f in files:
        safe_name = sanitize_filename(f.filename)
        if not safe_name.lower().endswith(".pdf"):
            errors.append(f"{safe_name}: not a PDF")
            PAPERS_PROCESSED_TOTAL.labels(status="rejected").inc()
            continue

        content = await f.read(_MAX_FILE_BYTES + 1)
        if len(content) > _MAX_FILE_BYTES:
            errors.append(f"{safe_name}: exceeds {config.MAX_FILE_SIZE_MB} MB limit")
            PAPERS_PROCESSED_TOTAL.labels(status="rejected").inc()
            continue
        if not is_pdf_bytes(content[:5]):
            errors.append(f"{safe_name}: invalid PDF file header")
            PAPERS_PROCESSED_TOTAL.labels(status="rejected").inc()
            continue

        file_digest = hashlib.sha256(content).hexdigest()
        if file_digest in seen_file_hashes:
            errors.append(f"{safe_name}: duplicate of {seen_file_hashes[file_digest]} (skipped)")
            PAPERS_PROCESSED_TOTAL.labels(status="rejected").inc()
            continue

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(content)
                tmp_path = tmp.name
            paper = await run_in_threadpool(paper_from_pdf, tmp_path, safe_name)
            text_digest = hashlib.sha256(paper["text"].lower().encode("utf-8")).hexdigest()
            if text_digest in seen_text_hashes:
                errors.append(f"{safe_name}: duplicate content of {seen_text_hashes[text_digest]} (skipped)")
                PAPERS_PROCESSED_TOTAL.labels(status="rejected").inc()
                continue
            papers.append(paper)
            seen_file_hashes[file_digest] = safe_name
            seen_text_hashes[text_digest] = safe_name
            PAPERS_PROCESSED_TOTAL.labels(status="accepted").inc()
        except Exception as exc:  # a bad file must not stop the others
            errors.append(f"{safe_name}: {exc}")
            PAPERS_PROCESSED_TOTAL.labels(status="error").inc()
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    if not papers:
        raise HTTPException(422, {"message": "No readable papers", "errors": errors})

    state = await run_in_threadpool(analyze, papers, title)
    rid = uuid.uuid4().hex[:8]
    out = {k: state[k] for k in ("ranking", "comparison", "gaps", "verification", "report")}
    out["summaries"] = state["summaries"]
    out["summary_sources"] = state.get("summary_sources", {})
    out["extracted"] = state.get("extracted", {})
    out["timings_ms"] = state.get("timings_ms", {})
    out["llm_mode"] = llm_mode()
    out["embedding_backend"] = active_embedding_backend()
    out["papers"] = {p["id"]: p["name"] for p in papers}
    out["errors"] = errors

    meta = store.save(rid, title, out)
    logger.info(
        "analysis_completed",
        extra={"report_id": rid, "paper_count": len(papers), "gap_count": len(out["gaps"])},
    )
    return {"id": rid, "created_at": meta["created_at"], **out}


@app.get("/reports")
def list_reports(limit: int = Query(default=20, ge=1, le=100)):
    return {"reports": store.list_recent(limit=limit)}


@app.get("/reports/{rid}")
def get_report_json(rid: str):
    if not is_valid_report_id(rid):
        raise HTTPException(400, "Invalid report id")
    data = store.get(rid)
    if data is None:
        raise HTTPException(404, "Unknown report id")
    return data


@app.get("/report/{rid}", response_class=PlainTextResponse)
def get_report(rid: str):
    if not is_valid_report_id(rid):
        raise HTTPException(400, "Invalid report id")
    if rid in RESULTS:
        return RESULTS[rid]["report"]
    markdown = store.get_markdown(rid)
    if markdown is None:
        raise HTTPException(404, "Unknown report id")
    return markdown


@app.delete("/report/{rid}")
def delete_report(rid: str):
    if not is_valid_report_id(rid):
        raise HTTPException(400, "Invalid report id")
    RESULTS.pop(rid, None)
    if not store.delete(rid):
        raise HTTPException(404, "Unknown report id")
    return {"deleted": True, "id": rid}
