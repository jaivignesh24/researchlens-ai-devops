"""Layer 6: Research Insights. Markdown literature-survey report."""


def _cell(value: object) -> str:
    """Escape pipes and collapse newlines so markdown tables never break."""
    return str(value).replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def _inline(value: object) -> str:
    """Collapse newlines in headings and bullet labels."""
    return str(value).replace("\r", " ").replace("\n", " ").strip()


def build_report(s) -> str:
    name = {p["id"]: p["name"] for p in s["papers"]}
    extracted = s.get("extracted", {})
    summary_sources = s.get("summary_sources", {})

    L = [
        "# Literature Survey Report",
        f"**Project:** {_inline(s['project_title'])}",
        f"**Papers analyzed:** {len(s['papers'])}",
        "",
        "## 1. Relevance ranking",
        "| Rank | Paper | Score |",
        "|---|---|---|",
    ]
    L += [f"| {i} | {_cell(r['name'])} | {r['score']} |" for i, r in enumerate(s["ranking"], 1)]
    L += ["", "## 2. Summaries (with evidence check)"]
    for pid, checks in s["verification"].items():
        source_mode = summary_sources.get(pid)
        heading = _inline(name[pid])
        if source_mode:
            heading = f"{heading} ({source_mode})"
        L.append(f"### {heading}")
        kws = extracted.get(pid, {}).get("keywords", [])
        if kws:
            L.append(f"*Keywords:* {', '.join(kws)}")
        for c in checks:
            tag = "[supported]" if c["supported"] else "[UNSUPPORTED]"
            note = " [polarity warning]" if c.get("polarity_warning") else ""
            L.append(f"- {tag}{note} {_inline(c['sentence'])} (score {c['score']})")
    L += ["", "## 3. Comparison", "| Paper | Method | Findings | Limitation |", "|---|---|---|---|"]
    L += [
        f"| {_cell(r['paper'])} | {_cell(r['method'])} | {_cell(r['findings'])} | {_cell(r['limitation'])} |"
        for r in s["comparison"]
    ]
    L += ["", "## 4. Research gaps"]
    for i, g in enumerate(s["gaps"], 1):
        L.append(f"{i}. **{_inline(g['gap'])}** (gap score {g['score']}; papers: {', '.join(g['papers'])})")
        L += [f"   - evidence from {_inline(e['paper'])}: \"{_inline(e['quote'])}\"" for e in g["evidence"][:3]]
    return "\n".join(L)
