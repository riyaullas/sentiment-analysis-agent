"""Shared, cached data access for the app pages (unchanged behaviour, moved out of streamlit_app.py)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from sentiment_agent.analytics import queries as Q
from sentiment_agent.db.database import Database
from sentiment_agent.runtime import resolve_runtime
from ui import pretty

DEMO_BANNER = ("**Demonstration data** — 1,000 synthetic ServiceNow-style tickets generated for this proof of "
               "concept. Sentiment shown is the model's prediction; it is not used to claim real-world accuracy.")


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


def sentiment_badge(cat: str) -> str:
    color = {"positive": "green", "neutral": "gray", "negative": "orange", "highly_unsatisfied": "red"}.get(cat, "gray")
    return f":{color}[{pretty(cat)}]"
