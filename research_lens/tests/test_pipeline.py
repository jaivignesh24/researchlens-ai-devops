from app.graph import analyze
from app.pdf_processor import paper_from_text

A = ("Retrieval Augmented Language Models for Science\n" + "We propose a retrieval augmented approach for scientific question answering. "
     "Our method uses a dense retriever and a reranker over millions of papers. Results show that the system outperforms baselines in accuracy. "
     "However, the approach cannot compare several papers at once and lacks verification of generated claims. ") * 6
B = ("Agents for Literature Synthesis\n" + "This paper presents an agent that retrieves papers and writes cited summaries. "
     "The framework uses a language model and a search tool. The agent achieves higher scores than human experts on synthesis. "
     "However, it lacks verification of generated claims and does not rank papers for a specific project. ") * 6


def test_full_pipeline():
    papers = [paper_from_text("a.pdf", A), paper_from_text("b.pdf", B)]
    s = analyze(papers, "Multi-agent research paper summarization with RAG")
    assert len(s["ranking"]) == 2
    assert s["gaps"], "expected at least one recurring gap"
    assert all(len(v) > 0 for v in s["verification"].values())
    assert "# Literature Survey Report" in s["report"]
