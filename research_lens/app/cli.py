"""Quick test without the web UI: python -m app.cli paper1.pdf paper2.pdf --title "My project" """
import argparse

from .graph import analyze
from .pdf_processor import paper_from_pdf


def main():
    ap = argparse.ArgumentParser(description="Run ResearchLens-AI pipeline from the command line.")
    ap.add_argument("pdfs", nargs="+", help="Paths to input PDF papers")
    ap.add_argument("--title", required=True, help="Project title for relevance ranking")
    ap.add_argument("--output", help="Optional path to save the generated Markdown report")
    a = ap.parse_args()
    report = analyze([paper_from_pdf(p) for p in a.pdfs], a.title)["report"]
    if a.output:
        with open(a.output, "w", encoding="utf-8") as fh:
            fh.write(report)
        print(f"Saved report to {a.output}")
    else:
        print(report)


if __name__ == "__main__":
    main()
