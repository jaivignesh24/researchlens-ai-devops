"""Agent 3: Relevance Ranking. Cosine similarity between the project title and each paper."""
from ..vector_store import embed, cosine


def run(state):
    q = embed([state["project_title"]])[0]
    rows = []
    for p in state["papers"]:
        rows.append({"paper_id": p["id"], "name": p["name"],
                     "score": round(cosine(q, state["store"].paper_vector(p["id"])), 3)})
    return {"ranking": sorted(rows, key=lambda r: -r["score"])}
