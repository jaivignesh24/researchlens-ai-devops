"""Layer 1: Presentation. Run: streamlit run frontend/streamlit_app.py"""
import os

import requests
import streamlit as st

API = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
st.set_page_config(page_title="ResearchLens-AI", layout="wide")


@st.cache_data(ttl=10, show_spinner=False)
def fetch_health(api_url: str):
    try:
        r = requests.get(f"{api_url}/health", timeout=5)
        if r.status_code == 200:
            return r.json()
    except requests.RequestException:
        pass
    return None


@st.cache_data(ttl=10, show_spinner=False)
def fetch_history(api_url: str):
    try:
        r = requests.get(f"{api_url}/reports?limit=10", timeout=5)
        if r.status_code == 200:
            return r.json().get("reports", [])
    except requests.RequestException:
        pass
    return []


def clear_sidebar_cache():
    fetch_health.clear()
    fetch_history.clear()


def render_analysis(d: dict):
    for e in d.get("errors", []):
        st.warning(e)

    checks_all = [c for checks in d.get("verification", {}).values() for c in checks]
    supported = sum(1 for c in checks_all if c.get("supported"))
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Papers analyzed", len(d.get("papers", {})))
    m2.metric("Supported claims", f"{supported}/{len(checks_all)}")
    m3.metric("Research gaps", len(d.get("gaps", [])))
    m4.metric("Report ID", d.get("id", "n/a"))

    extracted = d.get("extracted", {})
    summary_sources = d.get("summary_sources", {})

    t1, t2, t3, t4, t5 = st.tabs(["Ranking", "Summaries", "Comparison", "Research gaps", "Ask AI (RAG Chat)"])
    with t1:
        ranked_rows = [
            {"Rank": i, "Paper": r["name"], "Relevance Score": r["score"]}
            for i, r in enumerate(d.get("ranking", []), 1)
        ]
        st.dataframe(ranked_rows, width="stretch", hide_index=True)

    with t2:
        for pid, checks in d.get("verification", {}).items():
            paper_name = d.get("papers", {}).get(pid, pid)
            src_mode = summary_sources.get(pid)
            header = f"{paper_name} ({src_mode})" if src_mode else paper_name
            st.subheader(header)

            paper_info = extracted.get(pid, {})
            if paper_info.get("keywords"):
                st.caption("Keywords: " + ", ".join(paper_info["keywords"]))

            for c in checks:
                prefix = "✅ " if c.get("supported") else "⚠️ "
                warning = " *(polarity mismatch)*" if c.get("polarity_warning") else ""
                st.write(f"{prefix}{c['sentence']} *(score {c.get('score', 0)})*{warning}")
                if c.get("source"):
                    with st.expander("View source evidence"):
                        st.caption(c["source"])

            if paper_info:
                with st.expander("Extracted research details"):
                    st.markdown(f"**Title:** {paper_info.get('title', 'Not found')}")
                    for label, key in (
                        ("Objectives", "objectives"),
                        ("Methods", "methods"),
                        ("Results", "results"),
                        ("Limitations", "limitations"),
                    ):
                        items = paper_info.get(key, [])
                        st.markdown(f"**{label}:**")
                        if items:
                            for item in items:
                                st.write(f"- {item}")
                        else:
                            st.caption("Not found")

    with t3:
        st.dataframe(d.get("comparison", []), width="stretch", hide_index=True)

    with t4:
        gaps = d.get("gaps", [])
        if not gaps:
            st.info("No recurring research gaps were detected across the uploaded papers.")
        for g in gaps:
            st.markdown(f"**{g['gap']}**  \nscore {g['score']}, papers: {', '.join(g['papers'])}")
            for e in g.get("evidence", [])[:3]:
                st.caption(f"{e['paper']}: {e['quote']}")

    with t5:
        rid_chat = d.get("id")
        st.caption("Ask questions across your uploaded papers using RAG retrieval (Gemini when configured, else cited extractive mode).")
        all_chats = st.session_state.setdefault("chat_history", {})
        history_items = all_chats.setdefault(rid_chat or "default", [])

        for turn in history_items:
            with st.chat_message("user"):
                st.write(turn["question"])
            with st.chat_message("assistant"):
                st.write(turn["answer"])
                st.caption(f"Mode: `{turn.get('mode', 'extractive')}`")
                cits = turn.get("citations", [])
                if cits:
                    with st.expander("View cited source passages"):
                        for c in cits:
                            st.markdown(f"**[{c['index']}] {c['paper']}** *(score {c['score']})*")
                            st.caption(c["text"])

        with st.form(key=f"ask_form_{rid_chat}", clear_on_submit=True):
            q = st.text_input(
                "Ask a question about your research papers",
                placeholder="e.g., What are the limitations covered across these papers?",
            )
            submitted = st.form_submit_button("Ask", disabled=not rid_chat)

        if submitted and q.strip() and rid_chat:
            with st.spinner("Searching passages and generating answer..."):
                try:
                    resp = requests.post(
                        f"{API}/ask/{rid_chat}",
                        json={"question": q.strip(), "top_k": 4},
                        timeout=60,
                    )
                    if resp.status_code == 200:
                        history_items.append(resp.json())
                        st.rerun()
                    else:
                        st.error(resp.text)
                except requests.RequestException as exc:
                    st.error(f"Could not reach backend API at {API}: {exc}")

    timings = d.get("timings_ms", {})
    if timings:
        with st.expander("Pipeline timings (ms)"):
            timing_rows = [{"Agent": k, "Duration (ms)": v} for k, v in timings.items()]
            st.dataframe(timing_rows, width="stretch", hide_index=True)

    rid = d.get("id", "survey")
    st.download_button(
        "Download report (.md)",
        d["report"],
        file_name=f"literature_survey_{rid}.md",
        mime="text/markdown",
    )


with st.sidebar:
    st.header("System Status")
    health = fetch_health(API)
    max_files = 10
    if health and health.get("status") == "ok":
        max_files = int(health.get("max_upload_files", 10))
        st.success(f"Backend online (v{health.get('version', '?')})")
        st.caption(f"LLM mode: `{health.get('llm_mode', 'unknown')}`")
        st.caption(f"Embeddings: `{health.get('embedding_backend', 'unknown')}`")
    else:
        st.error("Backend unreachable")
        st.caption(f"API URL: `{API}`")

    if st.button("Refresh status", width="stretch"):
        clear_sidebar_cache()
        st.rerun()

    st.divider()
    st.header("Recent Analyses")
    history = fetch_history(API)
    if not history:
        st.caption("No persisted reports yet.")
    for item in history:
        col_open, col_del = st.columns([4, 1])
        label = f"{item['project_title'][:24]} ({item['id']})"
        if col_open.button(label, key=f"hist_{item['id']}", width="stretch"):
            try:
                resp = requests.get(f"{API}/reports/{item['id']}", timeout=15)
                if resp.status_code == 200:
                    st.session_state["active_report"] = resp.json()
                else:
                    st.error(f"Could not load report {item['id']}")
            except requests.RequestException as exc:
                st.error(f"Failed to load report: {exc}")
        if col_del.button("🗑", key=f"del_{item['id']}", help=f"Delete report {item['id']}"):
            try:
                resp = requests.delete(f"{API}/report/{item['id']}", timeout=10)
                if resp.status_code == 200:
                    if st.session_state.get("active_report", {}).get("id") == item["id"]:
                        st.session_state.pop("active_report", None)
                    clear_sidebar_cache()
                    st.rerun()
                else:
                    st.error(f"Could not delete report {item['id']}")
            except requests.RequestException as exc:
                st.error(f"Delete failed: {exc}")

st.title("ResearchLens-AI: Research Paper Analysis")

title = st.text_input("Your project title")
files = st.file_uploader(
    f"Upload 1 to {max_files} research papers (PDF)",
    type="pdf",
    accept_multiple_files=True,
)

if st.button("Run agents", disabled=not (title and files)):
    with st.spinner("Six agents are working..."):
        try:
            r = requests.post(
                f"{API}/analyze",
                data={"project_title": title},
                files=[("files", (f.name, f.getvalue(), "application/pdf")) for f in files],
                timeout=600,
            )
        except requests.RequestException as exc:
            st.error(f"Could not reach backend API at {API}: {exc}")
            st.stop()
    if r.status_code != 200:
        st.error(r.text)
        st.stop()
    st.session_state["active_report"] = r.json()
    clear_sidebar_cache()

if "active_report" in st.session_state:
    render_analysis(st.session_state["active_report"])

# sai