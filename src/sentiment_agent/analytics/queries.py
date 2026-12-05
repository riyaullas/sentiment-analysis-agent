"""Analytics over the demo ticket data (and TWCS aggregates). Pure functions returning DataFrames."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..db.database import Database

SENTIMENT_ORDER = ["positive", "neutral", "negative", "highly_unsatisfied"]
NO_FEEDBACK = "no_feedback"   # ticket without a customer comment: no customer sentiment to report
DISSATISFIED = ("negative", "highly_unsatisfied")


def load_ticket_sentiment(db: Database) -> pd.DataFrame:
    """One row per ticket.

    Customer sentiment exists only for tickets with a customer comment (`has_feedback`). For the others the stored
    prediction scores the ticket's own problem description, which is negative by nature ("Account locked out").
    That tone is kept as `issue_tone` but is NOT customer sentiment: `sentiment` is "no_feedback" and
    `is_dissatisfied` is NaN, so every share computed with .mean() uses tickets with feedback as its denominator.
    """
    from ..sentiment.dissatisfaction import needs_review

    df = db.query("SELECT * FROM ticket_sentiment")
    for c in ("opened_at", "resolved_at", "closed_at", "customer_comment_at"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["resolution_hours"] = (df["resolved_at"] - df["opened_at"]).dt.total_seconds() / 3600
    df["week"] = df["opened_at"].dt.to_period("W-SUN").dt.start_time
    df["has_feedback"] = df["sentiment_field"].eq("customer_comment")
    df["issue_tone"] = df["description_sentiment"]
    df["sentiment"] = df["sentiment"].where(df["has_feedback"], NO_FEEDBACK)
    df["is_dissatisfied"] = df["sentiment"].isin(DISSATISFIED).astype(float).where(df["has_feedback"])
    df["review_signals"] = [
        ",".join(needs_review(lab, txt)) if fb else ""
        for lab, txt, fb in zip(df["model_label"], df["customer_comment"].fillna(""), df["has_feedback"])]
    df["needs_review"] = df["review_signals"].ne("")
    df["is_open"] = ~df["state"].isin(["Resolved", "Closed"])
    return df


def sentiment_distribution(df: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    if by is None:
        out = df["sentiment"].value_counts().reindex(SENTIMENT_ORDER, fill_value=0).rename_axis("sentiment")
        out = out.reset_index(name="count")
        out["share"] = out["count"] / max(1, out["count"].sum())
        return out
    out = pd.crosstab(df[by], df["sentiment"]).reindex(columns=SENTIMENT_ORDER, fill_value=0)
    out["total"] = out.sum(axis=1)
    out["dissatisfied_share"] = (out["negative"] + out["highly_unsatisfied"]) / out["total"]
    return out.sort_values("dissatisfied_share", ascending=False)


def weekly_trend(df: pd.DataFrame) -> pd.DataFrame:
    """Per week: counts per sentiment, `total` = tickets with customer feedback (the denominator of
    dissatisfied_share) and `all_tickets` = every ticket opened that week, with or without feedback."""
    counts = df.groupby(["week", "sentiment"]).size().unstack(fill_value=0)
    w = counts.reindex(columns=SENTIMENT_ORDER, fill_value=0)
    w["total"] = w.sum(axis=1)
    w["all_tickets"] = counts.sum(axis=1)
    w["dissatisfied_share"] = (w["negative"] + w["highly_unsatisfied"]) / w["total"].replace(0, np.nan)
    return w.reset_index()


def anomalies(weekly: pd.DataFrame, z: float = 2.0) -> pd.DataFrame:
    """Flag weeks whose dissatisfied-ticket count (customer feedback only) is > z robust SDs above the median (MAD-based)."""
    s = weekly["negative"] + weekly["highly_unsatisfied"]
    med = s.median()
    mad = (s - med).abs().median() * 1.4826 or 1.0
    out = weekly.assign(dissatisfied=s, robust_z=(s - med) / mad)
    return out[out["robust_z"] > z]


def recurring_issues(df: pd.DataFrame, n_clusters: int = 12, seed: int = 0) -> tuple[pd.DataFrame, pd.Series]:
    """Group tickets into recurring issue clusters with TF-IDF + KMeans on the ticket text.

    Returns (cluster summary, cluster label per ticket index).
    """
    from sklearn.cluster import KMeans
    from sklearn.feature_extraction.text import TfidfVectorizer

    text = (df["short_description"].fillna("") + ". " + df["description"].fillna("")).str.lower()
    k = max(2, min(n_clusters, len(df) // 5))
    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=3, max_df=0.5)
    X = vec.fit_transform(text)
    km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(X)
    terms = np.array(vec.get_feature_names_out())
    labels = pd.Series(km.labels_, index=df.index, name="cluster")
    rows = []
    for c in range(k):
        members = df[labels == c]
        top = terms[np.argsort(km.cluster_centers_[c])[::-1][:6]]
        rows.append({
            "cluster": c, "top_terms": ", ".join(top), "tickets": len(members),
            "main_category": members["category"].mode().iat[0] if len(members) else "",
            "with_feedback": int(members["has_feedback"].sum()),
            "dissatisfied_share": members["is_dissatisfied"].mean() if members["has_feedback"].any() else float("nan"),
            "highly_unsatisfied": int((members["sentiment"] == "highly_unsatisfied").sum()),
            "reopened": int((members["reopen_count"] > 0).sum()),
            "peak_week": members["week"].value_counts().idxmax() if len(members) else None,
            "peak_week_tickets": int(members["week"].value_counts().max()) if len(members) else 0,
            "example": members["short_description"].iloc[0] if len(members) else "",
        })
    return pd.DataFrame(rows).sort_values("tickets", ascending=False), labels


def kpis(df: pd.DataFrame) -> dict:
    """Headline figures. Dissatisfaction uses tickets with customer feedback as its denominator; median resolution
    covers resolved tickets only, so it is reported with the number still open (which it cannot include)."""
    return {
        "tickets": int(len(df)),
        "with_feedback": int(df["has_feedback"].sum()),
        "open": int(df["is_open"].sum()),
        "dissatisfied_share": float(df["is_dissatisfied"].mean()),
        "highly_unsatisfied": int((df["sentiment"] == "highly_unsatisfied").sum()),
        "open_highly_unsatisfied": int(((df["sentiment"] == "highly_unsatisfied") & df["is_open"]).sum()),
        "sla_breach_rate": float(df["sla_breached"].mean()),
        "median_resolution_h": float(df["resolution_hours"].median()),
        "resolved_n": int(df["resolution_hours"].notna().sum()),
        "unresolved_n": int(df["resolution_hours"].isna().sum()),
    }


def sentiment_vs_operations(df: pd.DataFrame) -> pd.DataFrame:
    """Dissatisfaction rate by SLA breach and reopen status (association, not causation)."""
    g = df.assign(reopened=df["reopen_count"] > 0, sla=df["sla_breached"].astype(bool))
    return (g.groupby(["sla", "reopened"])["is_dissatisfied"].agg(["mean", "count"])
            .rename(columns={"mean": "dissatisfied_share", "count": "tickets"}).reset_index())
