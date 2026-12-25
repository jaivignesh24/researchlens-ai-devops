# syntax=docker/dockerfile:1.7
# Unified multi-stage Dockerfile for ResearchLens-AI.
# Targets:
#   - backend  (FastAPI + 6-agent LangGraph + RAG; fast offline build by default)
#   - frontend (Streamlit UI)
#
# Examples:
#   docker build --target backend  -t researchlens-backend:1.1.0  ./research_lens
#   docker build --target frontend -t researchlens-frontend:1.1.0 ./research_lens
#   docker build --target backend  --build-arg INSTALL_ML=true ./research_lens

# ---------------------------------------------------------------------------
# Stage 1: Shared slim base
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS python-base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/home/appuser

# ---------------------------------------------------------------------------
# Stage 2: Backend dependency builder
# ---------------------------------------------------------------------------
FROM python-base AS builder-backend

ARG INSTALL_ML=false
WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements-backend.txt requirements-ml.txt ./
RUN pip install --upgrade pip && \
    pip install -r requirements-backend.txt && \
    if [ "$INSTALL_ML" = "true" ]; then pip install -r requirements-ml.txt; fi

# ---------------------------------------------------------------------------
# Stage 3: Backend runtime (non-root UID 10001)
# ---------------------------------------------------------------------------
FROM python-base AS backend

ARG APP_VERSION=1.1.0
LABEL org.opencontainers.image.title="ResearchLens-AI Backend" \
      org.opencontainers.image.description="FastAPI + 6-agent LangGraph literature analysis service" \
      org.opencontainers.image.version="${APP_VERSION}"

ENV PATH="/opt/venv/bin:$PATH" \
    APP_ENV=production \
    APP_VERSION="${APP_VERSION}" \
    EMBED_BACKEND=auto \
    DATA_DIR=/app/data \
    REPORT_DIR=/app/reports \
    DB_PATH=/app/data/research_lens.db

# libgomp1 is required by faiss-cpu on Debian slim
RUN apt-get update && \
    apt-get install -y --no-install-recommends libgomp1 && \
    rm -rf /var/lib/apt/lists/* && \
    groupadd --gid 10001 appuser && \
    useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin appuser

WORKDIR /app

COPY --from=builder-backend /opt/venv /opt/venv
COPY --chown=appuser:appuser app ./app

RUN mkdir -p /app/data/papers /app/reports && \
    chown -R appuser:appuser /app/data /app/reports

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]

# ---------------------------------------------------------------------------
# Stage 4: Frontend dependency builder
# ---------------------------------------------------------------------------
FROM python-base AS builder-frontend

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements-frontend.txt ./
RUN pip install --upgrade pip && \
    pip install -r requirements-frontend.txt

# ---------------------------------------------------------------------------
# Stage 5: Frontend runtime (non-root UID 10001)
# ---------------------------------------------------------------------------
FROM python-base AS frontend

ARG APP_VERSION=1.1.0
LABEL org.opencontainers.image.title="ResearchLens-AI Frontend" \
      org.opencontainers.image.description="Streamlit presentation layer for ResearchLens-AI" \
      org.opencontainers.image.version="${APP_VERSION}"

ENV PATH="/opt/venv/bin:$PATH" \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    API_URL=http://backend:8000

RUN groupadd --gid 10001 appuser && \
    useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin appuser && \
    mkdir -p /home/appuser/.streamlit && \
    chown -R appuser:appuser /home/appuser/.streamlit

WORKDIR /app

COPY --from=builder-frontend /opt/venv /opt/venv
COPY --chown=appuser:appuser frontend ./frontend

USER 10001:10001

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)"

CMD ["streamlit", "run", "frontend/streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
