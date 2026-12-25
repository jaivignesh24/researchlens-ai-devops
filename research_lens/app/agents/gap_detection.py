"""Agent 5: Research Gap Detection. Group similar limitations across papers; score by recurrence,
relevance to the project title and amount of evidence."""
from .. import config
from ..vector_store import cosine, embed


def run(state):
    # Deterministic ordering avoids upload-order-sensitive greedy clusters
    items = sorted(
        ((p["name"], lim) for p in state["papers"] for lim in state["extracted"][p["id"]]["limitations"]),
        key=lambda x: (x[0], x[1]),
    )
    if not items:
        return {"gaps": []}
    vecs = embed([t for _, t in items])
    q = embed([state["project_title"]])[0]
    clusters = []  # each: {"centroid": vec, "members": [idx]}
    for i, v in enumerate(vecs):
        for c in clusters:
            if cosine(c["centroid"], v) >= config.GAP_CLUSTER_SIM:
                c["members"].append(i)
                c["centroid"] = vecs[c["members"]].mean(axis=0)
                break
        else:
            clusters.append({"centroid": v, "members": [i]})

    total_papers = max(1, len(state["papers"]))
    gaps = []
    for c in clusters:
        papers = {items[i][0] for i in c["members"]}
        recurrence = len(papers) / total_papers
        relevance = max(0.0, cosine(q, c["centroid"]))
        evidence = min(1.0, len(c["members"]) / 4)
        score = 0.5 * recurrence + 0.3 * relevance + 0.2 * evidence
        best = max(c["members"], key=lambda i: cosine(vecs[i], c["centroid"]))
        gaps.append({
            "gap": items[best][1],
            "score": round(score, 3),
            "papers": sorted(papers),
            "evidence": [{"paper": items[i][0], "quote": items[i][1]} for i in c["members"]],
        })
    return {"gaps": sorted(gaps, key=lambda g: (-g["score"], g["gap"]))[:5]}
