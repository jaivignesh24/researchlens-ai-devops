"""FastAPI integration tests (executed in CI/Docker where fastapi & httpx are installed)."""
import importlib
import os
import tempfile

import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402


def _make_pdf_bytes(text: str) -> bytes:
    """Create a valid single-page PDF using PyMuPDF if installed, else minimal raw PDF."""
    try:
        import fitz

        doc = fitz.open()
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(36, 36, 560, 760), text, fontsize=10)
        raw = doc.tobytes()
        doc.close()
        return raw
    except ImportError:
        import io

        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 10 Tf 36 750 Td ({safe[:1000]}) Tj ET".encode("latin-1", "ignore")
        objs = [
            b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n",
            b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n",
            b"3 0 obj<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >> /MediaBox [0 0 612 792] /Contents 5 0 R >>endobj\n",
            b"4 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n",
            f"5 0 obj<< /Length {len(stream)} >>stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
        ]
        buf = io.BytesIO()
        buf.write(b"%PDF-1.4\n")
        offsets = [0]
        for obj in objs:
            offsets.append(buf.tell())
            buf.write(obj)
        xref_pos = buf.tell()
        buf.write(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
        for off in offsets[1:]:
            buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
        buf.write(f"trailer<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
        return buf.getvalue()


@pytest.fixture()
def client(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setenv("DATA_DIR", os.path.join(tmp, "data"))
        monkeypatch.setenv("REPORT_DIR", os.path.join(tmp, "reports"))
        monkeypatch.setenv("DB_PATH", os.path.join(tmp, "data", "test.db"))
        monkeypatch.setenv("EMBED_BACKEND", "hash")

        import app.config as cfg
        import app.main as main_mod

        importlib.reload(cfg)
        importlib.reload(main_mod)
        yield TestClient(main_mod.app)


def test_health_and_metrics_endpoints(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "X-Request-ID" in r.headers
    assert r.headers["X-Content-Type-Options"] == "nosniff"

    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200

    m = client.get("/metrics")
    assert m.status_code == 200
    assert "research_lens_http_requests_total" in m.text


def test_analyze_rejects_invalid_uploads(client):
    r = client.post(
        "/analyze",
        data={"project_title": "Bad Upload"},
        files=[("files", ("notes.txt", b"hello world", "text/plain"))],
    )
    assert r.status_code == 422

    r2 = client.post(
        "/analyze",
        data={"project_title": "Spoofed Header"},
        files=[("files", ("fake.pdf", b"not-actually-a-pdf", "application/pdf"))],
    )
    assert r2.status_code == 422

    assert client.get("/report/not-valid-id!").status_code == 400
    assert client.get("/report/deadbeef").status_code == 404


def test_analyze_roundtrip_and_persistence(client):
    pytest.importorskip("fitz")
    sample_a = (
        "Retrieval Augmented Models for Science. "
        "We propose a retrieval augmented approach for scientific question answering. "
        "Our method uses a dense retriever and a reranker over millions of papers. "
        "Results show that the system outperforms baselines in accuracy. "
        "However, the approach lacks verification of generated claims and cannot compare papers. "
    ) * 5
    sample_b = (
        "Agents for Automated Literature Review. "
        "This paper presents an agent framework for cited summaries. "
        "The method uses a language model and a vector store. "
        "The agent achieves higher scores than baselines. "
        "However, it lacks verification of generated claims across multiple papers. "
    ) * 5

    r = client.post(
        "/analyze",
        data={"project_title": "Agentic AI Literature Survey"},
        files=[
            ("files", ("paper_a.pdf", _make_pdf_bytes(sample_a), "application/pdf")),
            ("files", ("paper_b.pdf", _make_pdf_bytes(sample_b), "application/pdf")),
        ],
    )
    assert r.status_code == 200, r.text
    data = r.json()
    rid = data["id"]
    assert len(data["ranking"]) == 2
    assert "# Literature Survey Report" in data["report"]
    assert "extracted" in data and len(data["extracted"]) == 2
    assert "summary_sources" in data and len(data["summary_sources"]) == 2
    assert set(data["timings_ms"].keys()) == {"extract", "summarize", "rank", "compare", "gaps", "verify"}

    # Duplicate upload should be skipped with a warning rather than counted twice
    dup = client.post(
        "/analyze",
        data={"project_title": "Dedup Check"},
        files=[
            ("files", ("copy1.pdf", _make_pdf_bytes(sample_a), "application/pdf")),
            ("files", ("copy2.pdf", _make_pdf_bytes(sample_a), "application/pdf")),
        ],
    )
    assert dup.status_code == 200
    assert len(dup.json()["papers"]) == 1
    assert any("duplicate" in e for e in dup.json()["errors"])
    client.delete(f"/report/{dup.json()['id']}")

    md = client.get(f"/report/{rid}")
    assert md.status_code == 200
    assert "Literature Survey Report" in md.text

    listed = client.get("/reports")
    assert listed.status_code == 200
    assert any(item["id"] == rid for item in listed.json()["reports"])

    detail = client.get(f"/reports/{rid}")
    assert detail.status_code == 200
    assert detail.json()["id"] == rid

    # RAG Q&A endpoint returns cited passages for valid questions
    ask = client.post(
        f"/ask/{rid}",
        json={"question": "What are the limitations of generated claims?", "top_k": 3},
    )
    assert ask.status_code == 200, ask.text
    ask_body = ask.json()
    assert ask_body["mode"] in ("extractive", "gemini")
    assert ask_body["answer"]
    assert ask_body["citations"]
    assert client.post(f"/ask/{rid}", json={"question": "   "}).status_code == 400
    assert client.post("/ask/invalid!", json={"question": "hi"}).status_code == 400
    assert client.post("/ask/deadbeef", json={"question": "hi"}).status_code == 404

    deleted = client.delete(f"/report/{rid}")
    assert deleted.status_code == 200
    assert client.get(f"/report/{rid}").status_code == 404
