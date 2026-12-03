import streamlit as st

from common import runtime
from sentiment_agent import __version__

st.title("About this application")
st.markdown(f"""
**Sentiment Analysis Agent** (v{__version__}) analyses IT service-management tickets and customer feedback,
classifies sentiment as **positive / neutral / negative / highly unsatisfied**, tracks dissatisfaction and
surfaces recurring issues and trends.

**How it works**
1. A pretrained transformer (`cardiffnlp/twitter-roberta-base-sentiment-latest`, used as-is — not fine-tuned)
   scores each text as negative / neutral / positive.
2. A transparent rule layer escalates *negative* texts with ≥ 2 dissatisfaction signals to *highly unsatisfied*
   and records why.
3. Results are stored in SQLite and analysed (distribution, tracker, TF-IDF clustering, weekly anomalies).

**Data used**
- *Demonstration:* 1,000 synthetic ServiceNow-style incident tickets generated for this proof of concept.
- *Research:* the public Customer Support on Twitter dataset (Kaggle, DOI 10.34740/kaggle/dsv/8841,
  CC BY-NC-SA 4.0). Only aggregate statistics are shown; raw tweets are not published.
- *Evaluation:* a human-labelled subset of TWCS (in progress).

**Privacy**: text entered in *Analyse text* is processed in memory and not stored. Runtime mode: `{runtime().mode}`.
""")
