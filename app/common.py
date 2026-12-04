"""Shared, cached data access for the app pages (unchanged behaviour, moved out of streamlit_app.py)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from sentiment_agent.analytics import queries as Q
from sentiment_agent.db.database import Database
from sentiment_agent.runtime import resolve_runtime


@st.cache_resource(show_spinner=False)
def runtime():
    return resolve_runtime()


@st.cache_data(show_spinner=False, ttl=600)
def tickets() -> pd.DataFrame:
    return Q.load_ticket_sentiment(Database(runtime().db_path))


@st.cache_data(show_spinner=False, ttl=600)
def clusters(n: int):
    df = tickets()
    summary, labels = Q.recurring_issues(df, n_clusters=n)
    return summary, labels


@st.cache_resource(show_spinner="Loading the sentiment model…")
def engine():
    from sentiment_agent.config import load_settings
    from sentiment_agent.sentiment import SentimentEngine
    from sentiment_agent.sentiment.backends import VaderBackend
    settings = load_settings()
    if runtime().backend == "vader":
        return SentimentEngine(settings, backend=VaderBackend())
    return SentimentEngine(settings)



@st.cache_data(show_spinner=False, ttl=3600)
def demo_vader_agreement() -> dict:
    """Agreement of the live VADER fallback with the stored RoBERTa predictions on the demo comments."""
    from sentiment_agent.config import load_settings
    from sentiment_agent.evaluation.backend_agreement import backend_agreement, vader_engine
    df = tickets()
    c = df[df["sentiment_field"] == "customer_comment"]
    return backend_agreement(c["customer_comment"].tolist(), c["model_label"].tolist(), c["sentiment"].tolist(),
                             vader_engine(load_settings()))
