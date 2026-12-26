"""Tests for core infrastructure modules: PDF processing, vector store, storage, report, logging, metrics."""
import json
import logging
import os
import tempfile

import numpy as np

from app.logging_config import JsonLogFormatter, request_id_var
from app.metrics import render_metrics
from app.pdf_processor import chunk_text, clean, is_pdf_bytes, paper_from_text, sanitize_filename
from app.report import build_report
from app.storage import ReportStore, is_valid_report_id
from app.vector_store import VectorStore, _hash_embed, cosine


def test_pdf_processor_utilities():
    assert clean("inter-\nnational   study\n\n\n\nend") == "international study\n\nend"
    assert sanitize_filename(r"C:\tmp\evil\..\survey.pdf") == "survey.pdf"
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_filename(None) == "paper.pdf"
    assert is_pdf_bytes(b"%PDF-1.7\n")
    assert not is_pdf_bytes(b"NOTPDF")

    chunks = chunk_text(" ".join(f"word{i}" for i in range(400)), size=180, overlap=30)
    assert len(chunks) == 3
    assert len(chunks[0].split()) == 180


def test_hash_embed_is_deterministic():
    v1 = _hash_embed(["multi-agent literature review"])
    v2 = _hash_embed(["multi-agent literature review"])
    assert np.allclose(v1, v2)
    assert abs(float(np.linalg.norm(v1[0])) - 1.0) < 1e-5
    assert cosine(v1[0], v2[0]) > 0.999


def test_vector_store_filtered_and_unfiltered_search():
    p1 = paper_from_text("one.pdf", "alpha neural transformer attention mechanism for biology papers " * 8)
    p2 = paper_from_text("two.pdf", "kubernetes container orchestration prometheus monitoring metrics " * 8)
    store = VectorStore()
    store.add_paper(p1)
    store.add_paper(p2)

    unfiltered = store.search("prometheus monitoring", k=1)
    assert len(unfiltered) == 1
    assert unfiltered[0]["paper_id"] == p2["id"]

    filtered = store.search("prometheus monitoring", k=1, paper_id=p1["id"])
    assert len(filtered) == 1
    assert filtered[0]["paper_id"] == p1["id"]
    assert store.paper_vector(p1["id"]).shape[0] > 0


def test_report_escapes_table_pipes_and_newlines():
    state = {
        "project_title": "Test Project",
        "papers": [{"id": "a1b2c3d4", "name": "paper|1.pdf"}],
        "ranking": [{"paper_id": "a1b2c3d4", "name": "paper|1.pdf", "score": 0.9}],
        "verification": {"a1b2c3d4": [{"sentence": "Alpha ≥ Beta.", "supported": True, "score": 0.88}]},
        "comparison": [{"paper": "paper|1.pdf", "method": "RAG | Graph\nHybrid", "findings": "Good", "limitation": "None"}],
        "gaps": [{"gap": "Limited datasets", "score": 0.7, "papers": ["paper|1.pdf"], "evidence": [{"paper": "paper|1.pdf", "quote": "small set"}]}],
    }
    md = build_report(state)
    assert "paper\\|1.pdf" in md
    assert "RAG \\| Graph Hybrid" in md
    assert "Alpha ≥ Beta." in md


def test_sqlite_report_store_persists_across_instances():
    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "data", "rl.db")
        report_dir = os.path.join(tmp, "reports")
        rid = "deadbeef"
        payload = {
            "papers": {"11112222": "alpha.pdf"},
            "errors": [],
            "gaps": [{"gap": "No OCR", "score": 0.6, "papers": ["alpha.pdf"], "evidence": []}],
            "report": "# Literature Survey Report\nUnicode: α β γ ≥",
        }

        s1 = ReportStore(db_path=db_path, report_dir=report_dir)
        meta = s1.save(rid, "Persistence Demo", payload)
        assert meta["id"] == rid
        assert meta["paper_count"] == 1

        # Simulate container restart with a fresh store instance
        s2 = ReportStore(db_path=db_path, report_dir=report_dir)
        loaded = s2.get(rid)
        assert loaded is not None
        assert loaded["project_title"] == "Persistence Demo"
        assert "α β γ ≥" in s2.get_markdown(rid)
        assert len(s2.list_recent()) == 1
        assert s2.healthcheck() == (True, "ok")
        assert not is_valid_report_id("../etc/passwd")

        # Chunks persist across instances and are deleted with the parent report
        s2.save_chunks(rid, [{"id": "11112222", "name": "alpha.pdf", "chunks": ["chunk one", "chunk two"]}])
        loaded_chunks = s2.get_chunks(rid)
        assert len(loaded_chunks) == 2
        assert loaded_chunks[0]["paper"] == "alpha.pdf"

        assert s2.delete(rid) is True
        assert s2.get(rid) is None
        assert s2.get_chunks(rid) == []


def test_json_log_formatter_and_metrics_render():
    token = request_id_var.set("req-1234")
    try:
        record = logging.LogRecord(
            name="research_lens.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello",
            args=(),
            exc_info=None,
        )
        parsed = json.loads(JsonLogFormatter().format(record))
        assert parsed["request_id"] == "req-1234"
        assert parsed["message"] == "hello"
    finally:
        request_id_var.reset(token)

    payload, content_type = render_metrics()
    assert b"text/plain" in content_type.encode("ascii") or "text/plain" in content_type
    assert isinstance(payload, bytes)
    assert len(payload) > 0
