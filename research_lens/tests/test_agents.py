"""Unit tests for each of the six ResearchLens-AI agents and Phase 2 correctness fixes."""
from app.agents import comparison, extraction, gap_detection, ranking, summarization, verification
from app.pdf_processor import paper_from_text
from app.vector_store import VectorStore

PAPER_A = (
    "Retrieval Augmented Language Models for Science\n"
    "We propose a retrieval augmented approach for scientific question answering. "
    "Our method uses a dense retriever and a reranker over millions of papers. "
    "Results show that the system outperforms baselines in accuracy. "
    "However, the approach cannot compare several papers at once and lacks verification of generated claims. "
) * 3

PAPER_B = (
    "Agents for Literature Synthesis\n"
    "This paper presents an agent that retrieves papers and writes cited summaries. "
    "The framework uses a language model and a search tool. "
    "The agent achieves higher scores than human experts on synthesis. "
    "However, it lacks verification of generated claims and does not rank papers for a specific project. "
) * 3


def _build_state(reverse: bool = False):
    papers = [paper_from_text("a.pdf", PAPER_A), paper_from_text("b.pdf", PAPER_B)]
    if reverse:
        papers = list(reversed(papers))
    store = VectorStore()
    for p in papers:
        store.add_paper(p)
    return {
        "project_title": "Multi-agent research paper summarization with RAG",
        "papers": papers,
        "store": store,
    }


def test_extraction_agent_fields():
    state = _build_state()
    out = extraction.run(state)["extracted"]
    assert len(out) == 2
    for p in state["papers"]:
        fields = out[p["id"]]
        assert fields["title"]
        assert fields["keywords"]
        assert fields["objectives"]
        assert fields["methods"]
        assert fields["results"]
        assert fields["limitations"]


def test_extraction_word_boundaries_abbreviations_and_title():
    noisy = (
        "arXiv:2501.00001v1\n"
        "https://example.org/paper\n"
        "author@university.edu\n"
        "Neural Indexing for Scientific Surveys\n"
        "A black-box encoder evaluates claims across Fig. 1 and Smith et al. benchmarks thoroughly."
    )
    assert extraction.extract_title(noisy, "fallback.pdf") == "Neural Indexing for Scientific Surveys"
    sents = extraction.sentences(noisy)
    assert any("Fig. 1 and Smith et al. benchmarks" in s for s in sents)
    assert extraction.pick(sents, "limitation", 3) == []
    assert extraction.pick(sents, "objective", 3) == []


def test_summarization_agent_extractive_and_sources():
    state = _build_state()
    state.update(extraction.run(state))
    result = summarization.run(state)
    summaries = result["summaries"]
    sources = result["summary_sources"]
    assert len(summaries) == 2
    assert set(sources.values()) == {"extractive"}
    for sents in summaries.values():
        assert 1 <= len(sents) <= 6


def test_summarization_excerpt_keeps_head_and_tail():
    long_text = ("INTRO " * 1000) + ("MIDDLE " * 500) + "FINAL LIMITATION SECTION."
    excerpt = summarization._excerpt_for_prompt(long_text)
    assert "INTRO" in excerpt
    assert "FINAL LIMITATION SECTION." in excerpt
    assert "..." in excerpt


def test_ranking_agent_sorted_descending():
    state = _build_state()
    ranking_rows = ranking.run(state)["ranking"]
    assert len(ranking_rows) == 2
    assert ranking_rows[0]["score"] >= ranking_rows[1]["score"]


def test_comparison_agent_rows():
    state = _build_state()
    state.update(extraction.run(state))
    rows = comparison.run(state)["comparison"]
    assert len(rows) == 2
    assert set(rows[0].keys()) == {"paper", "title", "method", "findings", "limitation"}


def test_gap_detection_agent_order_independent():
    s1 = _build_state(reverse=False)
    s1.update(extraction.run(s1))
    g1 = gap_detection.run(s1)["gaps"]

    s2 = _build_state(reverse=True)
    s2.update(extraction.run(s2))
    g2 = gap_detection.run(s2)["gaps"]

    assert g1 and g2
    assert [g["gap"] for g in g1] == [g["gap"] for g in g2]
    assert [g["score"] for g in g1] == [g["score"] for g in g2]


def test_gap_detection_handles_no_limitations():
    state = _build_state()
    state["extracted"] = {p["id"]: {"limitations": []} for p in state["papers"]}
    assert gap_detection.run(state)["gaps"] == []


def test_verification_agent_checks_sentences_and_polarity():
    state = _build_state()
    state.update(extraction.run(state))
    state.update(summarization.run(state))
    checks = verification.run(state)["verification"]
    assert len(checks) == 2
    for pid, items in checks.items():
        assert len(items) == len(state["summaries"][pid])
        for item in items:
            assert {"sentence", "supported", "score", "source"}.issubset(item.keys())
            assert isinstance(item["supported"], bool)

    # Flip polarity on an existing factual sentence from Paper A
    p_a = state["papers"][0]
    state["summaries"][p_a["id"]] = ["Results show that the system does not outperform baselines in accuracy."]
    flipped = verification.run(state)["verification"][p_a["id"]][0]
    assert flipped.get("polarity_warning") is True
