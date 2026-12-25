"""Layer 4: orchestration. LangGraph pipeline; falls back to a plain sequence if LangGraph is missing."""
import logging
import time

from .agents import comparison, extraction, gap_detection, ranking, summarization, verification
from .metrics import (
    ACTIVE_ANALYSES,
    AGENT_DURATION_SECONDS,
    ANALYSES_TOTAL,
    ANALYSIS_DURATION_SECONDS,
    record_pipeline_summary,
)
from .report import build_report
from .state import AnalysisState
from .vector_store import VectorStore

logger = logging.getLogger("research_lens.graph")

STEPS = [
    ("extract", extraction.run),
    ("summarize", summarization.run),
    ("rank", ranking.run),
    ("compare", comparison.run),
    ("gaps", gap_detection.run),
    ("verify", verification.run),
]


def _instrument(name: str, fn, timings_ms: dict[str, float] | None = None):
    def wrapped(state: AnalysisState):
        start = time.perf_counter()
        result = fn(state)
        elapsed = time.perf_counter() - start
        duration_ms = round(elapsed * 1000, 2)
        if timings_ms is not None:
            timings_ms[name] = duration_ms
        AGENT_DURATION_SECONDS.labels(agent=name).observe(elapsed)
        logger.info("agent_step_completed", extra={"agent": name, "duration_ms": duration_ms})
        return result

    return wrapped


def build_graph(timings_ms: dict[str, float] | None = None):
    from langgraph.graph import END, StateGraph

    g = StateGraph(AnalysisState)
    for name, fn in STEPS:
        g.add_node(name, _instrument(name, fn, timings_ms))
    g.set_entry_point(STEPS[0][0])
    for (a, _), (b, _) in zip(STEPS, STEPS[1:]):
        g.add_edge(a, b)
    g.add_edge(STEPS[-1][0], END)
    return g.compile()


def analyze(papers: list[dict], project_title: str) -> AnalysisState:
    store = VectorStore()
    for p in papers:
        store.add_paper(p)

    timings_ms: dict[str, float] = {}
    state: AnalysisState = {
        "project_title": project_title,
        "papers": papers,
        "store": store,
        "timings_ms": timings_ms,
    }

    ACTIVE_ANALYSES.inc()
    pipeline_start = time.perf_counter()
    try:
        try:
            state = build_graph(timings_ms).invoke(state)
        except ImportError:
            for name, fn in STEPS:
                state.update(_instrument(name, fn, timings_ms)(state))
        state["timings_ms"] = dict(timings_ms)
        state["report"] = build_report(state)
        record_pipeline_summary(state)
        ANALYSES_TOTAL.labels(status="success").inc()
        return state
    except Exception:
        ANALYSES_TOTAL.labels(status="error").inc()
        raise
    finally:
        ANALYSIS_DURATION_SECONDS.observe(time.perf_counter() - pipeline_start)
        ACTIVE_ANALYSES.dec()
