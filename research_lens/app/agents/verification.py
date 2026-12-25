"""Agent 6: Evidence Verification. Each summary sentence must be supported by a retrieved source chunk."""
import re

from .. import config

_NEGATIONS = {"not", "no", "never", "neither", "nor", "without", "fails", "fail", "cannot", "lacks", "lack", "unable"}


def tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{4,}", s.lower()))


def _all_words(s: str) -> set[str]:
    return set(re.findall(r"[a-z']+", s.lower()))


def _has_polarity_conflict(claim: str, evidence_text: str) -> bool:
    """Detect simple negation flips against the most similar sentence in the evidence chunk."""
    claim_toks = tokens(claim)
    if not claim_toks:
        return False
    claim_neg = bool(_all_words(claim) & _NEGATIONS)
    ev_sents = re.split(r"(?<=[.!?])\s+", evidence_text.replace("\n", " "))
    best_sent, best_overlap = "", 0.0
    for s in ev_sents:
        st = tokens(s)
        if not st:
            continue
        ov = len(claim_toks & st) / max(1, len(claim_toks))
        if ov > best_overlap:
            best_overlap = ov
            best_sent = s
    if best_overlap < 0.5 or not best_sent:
        return False
    ev_neg = bool(_all_words(best_sent) & _NEGATIONS)
    return claim_neg != ev_neg


def run(state):
    result = {}
    for p in state["papers"]:
        checked = []
        for sent in state["summaries"][p["id"]]:
            hits = state["store"].search(sent, k=2, paper_id=p["id"])
            if not hits:
                checked.append({"sentence": sent, "supported": False, "score": 0.0, "source": None})
                continue
            t = tokens(sent)
            best_entry = None
            for hit in hits:
                overlap = len(t & tokens(hit["text"])) / max(1, len(t))
                raw_score = max(hit["score"], overlap)
                conflict = _has_polarity_conflict(sent, hit["text"])
                adjusted = raw_score * 0.4 if conflict else raw_score
                entry = {
                    "sentence": sent,
                    "supported": adjusted >= config.SUPPORT_THRESHOLD,
                    "score": round(adjusted, 3),
                    "source": hit["text"][:240],
                }
                if conflict:
                    entry["polarity_warning"] = True
                if best_entry is None or entry["score"] > best_entry["score"]:
                    best_entry = entry
            checked.append(best_entry)
        result[p["id"]] = checked
    return {"verification": result}
