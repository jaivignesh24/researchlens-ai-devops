"""End-to-end HTTP smoke test for a running ResearchLens-AI backend."""
import argparse
import io
import json
import sys
import time
import urllib.error
import urllib.request
import uuid


def _make_sample_pdf(text: str) -> bytes:
    """Build a valid minimal single-page PDF without external dependencies."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = [escaped[i:i + 90] for i in range(0, len(escaped), 90)]
    ops = ["BT /F1 10 Tf 36 760 Td 14 TL"]
    for line in lines:
        ops.append(f"({line}) Tj T*")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1", "ignore")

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
    buf.write(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(f"trailer<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return buf.getvalue()


def _multipart(fields: dict[str, str], files: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    boundary = f"----ResearchLens{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    for field, filename, payload in files:
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: application/pdf\r\n\r\n".encode("utf-8") + payload + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _wait_ready(base_url: str, timeout: int) -> None:
    deadline = time.time() + timeout
    last_err = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/health/ready", timeout=5) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:
            last_err = exc
        time.sleep(2)
    raise RuntimeError(f"Backend did not become ready within {timeout}s: {last_err}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test a live ResearchLens-AI API instance.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--wait-seconds", type=int, default=30)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    _wait_ready(base, args.wait_seconds)
    print(f"[ok] {base}/health/ready")

    with urllib.request.urlopen(f"{base}/health", timeout=10) as resp:
        health = json.loads(resp.read().decode("utf-8"))
        assert health.get("status") == "ok", f"Unexpected health: {health}"
    print(f"[ok] /health version={health.get('version')} llm_mode={health.get('llm_mode')}")

    with urllib.request.urlopen(f"{base}/metrics", timeout=10) as resp:
        metrics_text = resp.read().decode("utf-8")
        assert "research_lens_http_requests_total" in metrics_text
    print("[ok] /metrics exposes research_lens_* series")

    pdf_a = _make_sample_pdf(
        "Retrieval Augmented Language Models for Science. "
        "We propose a retrieval augmented approach for scientific question answering. "
        "Our method uses a dense retriever and a reranker over millions of papers. "
        "Results show that the system outperforms baselines in accuracy. "
        "However, the approach lacks verification of generated claims and cannot compare several papers."
    )
    pdf_b = _make_sample_pdf(
        "Agents for Literature Synthesis. "
        "This paper presents an agent framework that retrieves papers and writes cited summaries. "
        "The method uses a language model and a search tool. "
        "The agent achieves higher scores than baselines on synthesis. "
        "However, it lacks verification of generated claims and does not rank papers for a project."
    )
    body, content_type = _multipart(
        {"project_title": "Smoke Test Multi-Agent Literature Survey"},
        [("files", "smoke_a.pdf", pdf_a), ("files", "smoke_b.pdf", pdf_b)],
    )
    req = urllib.request.Request(
        f"{base}/analyze",
        data=body,
        headers={"Content-Type": content_type},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    rid = result["id"]
    assert len(result["ranking"]) == 2
    assert "# Literature Survey Report" in result["report"]
    print(f"[ok] /analyze created report id={rid} papers={len(result['papers'])} gaps={len(result['gaps'])}")

    with urllib.request.urlopen(f"{base}/report/{rid}", timeout=10) as resp:
        md = resp.read().decode("utf-8")
        assert "Literature Survey Report" in md
    print(f"[ok] /report/{rid} returned markdown report")

    del_req = urllib.request.Request(f"{base}/report/{rid}", method="DELETE")
    with urllib.request.urlopen(del_req, timeout=10) as resp:
        assert resp.status == 200
    print(f"[ok] DELETE /report/{rid} cleaned up smoke test artifact")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[fail] {exc}", file=sys.stderr)
        raise SystemExit(1)
