import json
import os
import uuid

import streamlit as st
from langgraph.types import Command

from scout.graph import build_graph
from scout.render import to_markdown

st.set_page_config(page_title="Talent Market Scout")
try:
    os.environ.update({k: str(v) for k, v in st.secrets.items()})  # hosted deployment
except Exception:
    pass


@st.cache_resource
def graph():
    return build_graph()


def run(step):
    config = {"configurable": {"thread_id": st.session_state.thread,
                               "user_id": st.session_state.user}, "max_concurrency": 3}
    with st.spinner("Scouting the market..."):
        try:
            st.session_state.result = graph().invoke(step, config)
        except Exception as exc:
            st.error(f"The run failed ({type(exc).__name__}). Check your API keys and try again.")
            st.stop()
    st.rerun()


st.title("Talent Market Scout")
user = st.sidebar.text_input("Your name (remembers your currency)", "default")
st.session_state.user = user or "default"
with st.form("request"):
    text = st.text_input("Who are you hiring, and where?", placeholder="Data Analyst, Bangalore")
    seniority = st.text_input("Seniority (optional)")
    currency = st.text_input("Currency (optional, e.g. USD)").upper()
    review = st.checkbox("Let me review the search plan", value=True)
    if st.form_submit_button("Scout the market") and text.strip():
        st.session_state.thread = str(uuid.uuid4())
        run({"request": text, "auto_approve": not review,
             "details": {"seniority": seniority, "currency": currency}})

result = st.session_state.get("result")
if result and "__interrupt__" in result:
    ask = result["__interrupt__"][0].value
    key = st.session_state.thread + str(len(result.get("qa", [])))
    if ask["type"] == "clarify":
        answers = [st.text_input(q, key=f"{key}{i}") for i, q in enumerate(ask["questions"])]
        if st.button("Send answers"):
            run(Command(resume=answers))
    else:
        plan = ask["plan"]
        st.subheader("Search plan")
        titles = st.text_area("Job titles to search (one per line)",
                              "\n".join(plan["titles"]), key=key + "t")
        where = st.text_input("Location (leave blank for the whole country)",
                              plan["where"], key=key + "w")
        days = st.slider("Postings from the last (days)", 1, 180,
                         plan["max_days_old"], key=key + "d")
        if st.button("Approve plan and fetch"):
            run(Command(resume={
                "titles": [t.strip() for t in titles.splitlines() if t.strip()] or plan["titles"],
                "where": where.strip(), "max_days_old": days}))
elif result and "brief" in result:
    brief = result["brief"]
    st.markdown(to_markdown(brief))
    top = brief["market"]["skills"]["top"]
    if top:
        st.bar_chart({"postings": {s["skill"]: s["postings"] for s in top}})
    st.download_button("Download JSON", json.dumps(brief, indent=2), "brief.json")
    st.download_button("Download Markdown", to_markdown(brief), "brief.md")
