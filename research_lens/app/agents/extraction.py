"""Agent 1: Information Extraction. Title, keywords, objectives, methods, results, limitations."""
import re
from collections import Counter

STOP = set(
    "the and for with that this from are was were which have has not but can been their these using used use "
    "also our than such into more most over between both its they them paper model models method results "
    "were will would could should about through based while where when what only other same some very "
    "however therefore thus show shows shown work".split()
)

SECTION_KEYS = {
    "objective": ["we propose", "we present", "this paper", "aim", "objective", "we introduce"],
    "method": ["method", "approach", "architecture", "we use", "framework", "pipeline", "trained"],
    "result": ["result", "outperform", "achieve", "improve", "accuracy", "score", "show that"],
    "limitation": ["limitation", "however", "future work", "fails", "cannot", "challenge", "remains", "does not", "lack"],
}

_SECTION_PATTERNS = {
    key: [
        re.compile(r"\b" + re.escape(phrase) + r"\w*\b" if " " not in phrase else re.escape(phrase), re.IGNORECASE)
        for phrase in phrases
    ]
    for key, phrases in SECTION_KEYS.items()
}

# Protect common academic abbreviations before sentence splitting
_ABBREV_RE = re.compile(
    r"\b(et al|e\.g|i\.e|vs|Fig|Eq|Sec|Ref|Dr|Prof|No|Vol|pp)\.",
    re.IGNORECASE,
)
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_BOILERPLATE_TITLE_RE = re.compile(
    r"^(arxiv:\S+|https?://\S+|proceedings of\b|preprint\b|page \d+\b|\d+$)",
    re.IGNORECASE,
)


def sentences(text: str) -> list[str]:
    normalized = text.replace("\n", " ")
    # Temporarily replace abbreviation dots with a sentinel so sentences stay intact
    protected = _ABBREV_RE.sub(lambda m: m.group(0).replace(".", "\u00b7"), normalized)
    parts = _SENT_SPLIT_RE.split(protected)
    return [
        s.replace("\u00b7", ".").strip()
        for s in parts
        if 30 < len(s.strip()) < 400
    ]


def pick(sents: list[str], key_or_patterns, n: int = 3) -> list[str]:
    if isinstance(key_or_patterns, str):
        patterns = _SECTION_PATTERNS[key_or_patterns]
    else:
        patterns = [
            re.compile(r"\b" + re.escape(k) + r"\w*\b" if " " not in k else re.escape(k), re.IGNORECASE)
            for k in key_or_patterns
        ]
    scored = [(sum(1 for pat in patterns if pat.search(s)), s) for s in sents]
    return [s for sc, s in sorted(scored, key=lambda x: -x[0])[:n] if sc > 0]


def extract_title(text: str, fallback_name: str) -> str:
    for line in text.split("\n"):
        cleaned = line.strip()
        if len(cleaned) <= 8:
            continue
        if _BOILERPLATE_TITLE_RE.search(cleaned) or "@" in cleaned:
            continue
        return cleaned[:150]
    first = next((line.strip() for line in text.split("\n") if len(line.strip()) > 8), fallback_name)
    return first[:150]


def run(state):
    out = {}
    for p in state["papers"]:
        text = p["text"]
        sents = sentences(text)
        words = [w for w in re.findall(r"[a-zA-Z]{4,}", text.lower()) if w not in STOP]
        out[p["id"]] = {
            "title": extract_title(text, p["name"]),
            "keywords": [w for w, _ in Counter(words).most_common(6)],
            "objectives": pick(sents, "objective", 2),
            "methods": pick(sents, "method", 2),
            "results": pick(sents, "result", 2),
            "limitations": pick(sents, "limitation", 3),
        }
    return {"extracted": out}
