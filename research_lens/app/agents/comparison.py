"""Agent 4: Paper Comparison. Side-by-side table of method, findings and limitations."""


def short(items, n=1):
    return " ".join(items[:n]) if items else "Not found"


def run(state):
    rows = []
    for p in state["papers"]:
        ex = state["extracted"][p["id"]]
        rows.append({"paper": p["name"], "title": ex["title"], "method": short(ex["methods"]),
                     "findings": short(ex["results"]), "limitation": short(ex["limitations"])})
    return {"comparison": rows}
