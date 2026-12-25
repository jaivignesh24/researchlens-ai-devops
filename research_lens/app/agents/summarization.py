"""Agent 2: Summarization. LLM summary when a key exists, else extractive (top-scored sentences)."""
from collections import Counter
import re

from .. import llm
from .extraction import STOP, sentences

_INTRO_RE = re.compile(r"^(here (is|are)|sure,|below is|summary:)\b", re.IGNORECASE)
_MAX_PROMPT_CHARS = 6000
_HEAD_CHARS = 4000
_TAIL_CHARS = 2000


def _excerpt_for_prompt(text: str) -> str:
    """Keep both opening sections and conclusion/limitations for long papers."""
    if len(text) <= _MAX_PROMPT_CHARS:
        return text
    return f"{text[:_HEAD_CHARS]}\n...\n{text[-_TAIL_CHARS:]}"


def extractive(text: str, n: int = 5) -> list[str]:
    sents = sentences(text)
    if not sents:
        return []
    words = [w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in STOP]
    freq = Counter(words)

    def _score(idx: int) -> float:
        toks = [w for w in re.findall(r"[a-z]{4,}", sents[idx].lower()) if w not in STOP]
        if not toks:
            return 0.0
        return -sum(freq[w] for w in toks) / (len(sents[idx].split()) + 5)

    scored = sorted(range(len(sents)), key=_score)
    keep = sorted(scored[:n])  # keep original order
    return [sents[i] for i in keep]


def _parse_llm_lines(reply: str) -> list[str]:
    lines = []
    for raw in reply.split("\n"):
        cleaned = re.sub(r"^[-*\d.\s]+", "", raw).strip()
        if len(cleaned) <= 20 or _INTRO_RE.search(cleaned):
            continue
        lines.append(cleaned)
    return lines[:6]


def run(state):
    out = {}
    sources = {}
    for p in state["papers"]:
        ex = state["extracted"][p["id"]]
        prompt = (
            "Summarize this research paper in 5 short, simple sentences covering objective, method, "
            "results and limitation. Use only facts from the text. One sentence per line.\n\n"
            f"Objectives: {ex['objectives']}\nMethods: {ex['methods']}\nResults: {ex['results']}\n"
            f"Limitations: {ex['limitations']}\n\nText:\n{_excerpt_for_prompt(p['text'])}"
        )
        reply = llm.generate(prompt)
        lines = _parse_llm_lines(reply) if reply else []
        if lines:
            out[p["id"]] = lines
            sources[p["id"]] = "gemini"
        else:
            out[p["id"]] = extractive(p["text"])
            sources[p["id"]] = "extractive"
    return {"summaries": out, "summary_sources": sources}
