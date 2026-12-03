import streamlit as st

import ui
from common import runtime
from sentiment_agent import __version__

ui.page_header("About", "What this application does, how it works and which data it uses.",
               badges=(f":gray-badge[Version {__version__}]",))
st.markdown("**Sentiment Analysis Agent** analyses IT service-management tickets and customer feedback, classifies "
            "sentiment as **positive / neutral / negative / highly unsatisfied**, tracks dissatisfaction and "
            "surfaces recurring issues and trends.")

ui.section("How it works")
steps = [
    (":material/psychology:", "1 · Model",
     "A pretrained transformer (`cardiffnlp/twitter-roberta-base-sentiment-latest`, used as-is, not fine-tuned) "
     "scores each text as negative, neutral or positive."),
    (":material/rule:", "2 · Rules",
     "A transparent rule layer escalates *negative* texts with at least 2 dissatisfaction signals to "
     "*highly unsatisfied*, and records why."),
    (":material/insights:", "3 · Analytics",
     "Results are stored in SQLite and analysed: distribution, tracker, TF-IDF clustering and weekly anomalies."),
]
for col, (icon, title, body) in zip(st.columns(3), steps):
    with col.container(border=True, height="stretch"):
        st.markdown(f"**{icon} {title}**")
        st.markdown(body)

ui.section("Data")
data = [
    (ui.DATA_SOURCES["synthetic"][0], "Demonstration",
     "1,000 synthetic ServiceNow-style incident tickets generated for this proof of concept."),
    (ui.DATA_SOURCES["real"][0], "Research",
     "The public Customer Support on Twitter dataset (Kaggle, DOI 10.34740/kaggle/dsv/8841, CC BY-NC-SA 4.0). "
     "Only aggregate statistics are shown; raw tweets are not published."),
    (":gray-badge[:material/fact_check: Human labels]", "Evaluation",
     "A human-labelled subset of TWCS (in progress). The only data used to measure accuracy."),
]
for col, (badge, title, body) in zip(st.columns(3), data):
    with col.container(border=True, height="stretch"):
        st.markdown(f"**{title}**  \n{badge}")
        st.markdown(body)

ui.section("Privacy")
st.markdown("Text entered in *Analyse text* is processed in memory and not stored.")
st.caption(f"Runtime mode: {runtime().mode}.")
