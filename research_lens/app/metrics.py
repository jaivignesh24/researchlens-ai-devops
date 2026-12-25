"""Prometheus metrics instrumentation with graceful fallback."""
from threading import Lock

CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"

try:
    from prometheus_client import CONTENT_TYPE_LATEST as _PROM_CONTENT_TYPE
    from prometheus_client import (
        CollectorRegistry,
        Counter,
        Gauge,
        Histogram,
        PlatformCollector,
        ProcessCollector,
        generate_latest,
    )

    CONTENT_TYPE_LATEST = _PROM_CONTENT_TYPE
    _PROM_AVAILABLE = True
except ImportError:
    _PROM_AVAILABLE = False


class _FallbackMetric:
    """No-op metric used only when prometheus_client is unavailable."""

    def __init__(self, *args, **kwargs):
        self._lock = Lock()
        self._value = 0.0

    def labels(self, *args, **kwargs):
        return self

    def inc(self, amount: float = 1.0):
        with self._lock:
            self._value += amount

    def dec(self, amount: float = 1.0):
        with self._lock:
            self._value -= amount

    def observe(self, value: float):
        with self._lock:
            self._value = value

    def set(self, value: float):
        with self._lock:
            self._value = value


if _PROM_AVAILABLE:
    REGISTRY = CollectorRegistry(auto_describe=True)
    # Expose backend CPU, RSS memory, open FDs, and Python runtime info
    try:
        ProcessCollector(registry=REGISTRY)
    except Exception:
        pass
    try:
        PlatformCollector(registry=REGISTRY)
    except Exception:
        pass

    BACKEND_HEALTHY = Gauge(
        "research_lens_backend_healthy",
        "Backend readiness status (1 = healthy storage & API, 0 = degraded).",
        registry=REGISTRY,
    )
    BACKEND_HEALTHY.set(1)

    HTTP_REQUESTS_TOTAL = Counter(
        "research_lens_http_requests_total",
        "Total HTTP requests handled by the ResearchLens-AI API.",
        ["method", "path", "status"],
        registry=REGISTRY,
    )
    HTTP_REQUEST_DURATION_SECONDS = Histogram(
        "research_lens_http_request_duration_seconds",
        "HTTP request latency in seconds.",
        ["method", "path"],
        buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0, 60.0),
        registry=REGISTRY,
    )
    ANALYSES_TOTAL = Counter(
        "research_lens_analyses_total",
        "Total multi-agent analysis runs by terminal status.",
        ["status"],
        registry=REGISTRY,
    )
    ANALYSIS_DURATION_SECONDS = Histogram(
        "research_lens_analysis_duration_seconds",
        "End-to-end duration of the 6-agent analysis pipeline in seconds.",
        buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0, 30.0, 60.0, 120.0),
        registry=REGISTRY,
    )
    AGENT_DURATION_SECONDS = Histogram(
        "research_lens_agent_duration_seconds",
        "Execution latency of each individual agent step in seconds.",
        ["agent"],
        buckets=(0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 10.0, 30.0),
        registry=REGISTRY,
    )
    PAPERS_PROCESSED_TOTAL = Counter(
        "research_lens_papers_processed_total",
        "Total uploaded PDFs processed by outcome.",
        ["status"],
        registry=REGISTRY,
    )
    VERIFICATION_SENTENCES_TOTAL = Counter(
        "research_lens_verification_sentences_total",
        "Total summary sentences checked by the verification agent.",
        ["supported"],
        registry=REGISTRY,
    )
    GAPS_DETECTED_TOTAL = Counter(
        "research_lens_gaps_detected_total",
        "Total research gaps surfaced across all completed analyses.",
        registry=REGISTRY,
    )
    ACTIVE_ANALYSES = Gauge(
        "research_lens_active_analyses",
        "Number of multi-agent analyses currently executing.",
        registry=REGISTRY,
    )
else:
    REGISTRY = None
    BACKEND_HEALTHY = _FallbackMetric()
    HTTP_REQUESTS_TOTAL = _FallbackMetric()
    HTTP_REQUEST_DURATION_SECONDS = _FallbackMetric()
    ANALYSES_TOTAL = _FallbackMetric()
    ANALYSIS_DURATION_SECONDS = _FallbackMetric()
    AGENT_DURATION_SECONDS = _FallbackMetric()
    PAPERS_PROCESSED_TOTAL = _FallbackMetric()
    VERIFICATION_SENTENCES_TOTAL = _FallbackMetric()
    GAPS_DETECTED_TOTAL = _FallbackMetric()
    ACTIVE_ANALYSES = _FallbackMetric()


def metrics_available() -> bool:
    return _PROM_AVAILABLE


def render_metrics() -> tuple[bytes, str]:
    """Serialize all registered Prometheus metrics."""
    if _PROM_AVAILABLE and REGISTRY is not None:
        return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
    body = "# prometheus_client not installed; metrics disabled\n"
    return body.encode("utf-8"), CONTENT_TYPE_LATEST


def record_pipeline_summary(state: dict) -> None:
    """Update domain-level counters after a pipeline run finishes."""
    for checks in state.get("verification", {}).values():
        for item in checks:
            supported_label = "true" if item.get("supported") else "false"
            VERIFICATION_SENTENCES_TOTAL.labels(supported=supported_label).inc()
    gap_count = len(state.get("gaps", []))
    if gap_count:
        GAPS_DETECTED_TOTAL.inc(gap_count)
