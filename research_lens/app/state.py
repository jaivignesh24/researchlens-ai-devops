"""Shared LangGraph state: every agent reads from and writes to this."""
from typing import Any, TypedDict


class AnalysisState(TypedDict, total=False):
    project_title: str
    papers: list[dict]          # [{id, name, text, chunks}]
    store: Any                  # VectorStore
    extracted: dict             # paper_id -> structured fields
    summaries: dict             # paper_id -> [sentences]
    summary_sources: dict       # paper_id -> "gemini" | "extractive"
    ranking: list[dict]         # sorted [{paper_id, name, score}]
    comparison: list[dict]      # table rows
    gaps: list[dict]            # [{gap, score, evidence:[...]}]
    verification: dict          # paper_id -> [{sentence, supported, score, source}]
    timings_ms: dict            # per-agent latency in milliseconds
    report: str
