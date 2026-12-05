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
    return add_itsm_fields(df)


# ---------------------------------------------------------------- ITSM priority and SLA (separate from sentiment)
# ServiceNow priority matrix: impact (1 high .. 3 low) x urgency (1 high .. 3 low) -> priority 1 (Critical) .. 5.
PRIORITY_MATRIX = {(1, 1): 1, (1, 2): 2, (2, 1): 2, (1, 3): 3, (2, 2): 3, (3, 1): 3, (2, 3): 4, (3, 2): 4, (3, 3): 5}
SENTIMENT_SEVERITY = {"highly_unsatisfied": 3, "negative": 2, "neutral": 1, "positive": 0, NO_FEEDBACK: -1}


def priority_rank(priority, impact=None, urgency=None) -> int:
    """1 (Critical) .. 5 (Planning) from the ticket's priority field ("1 - Critical"); if that is missing or
    unreadable, from impact x urgency with the standard matrix; 9 when neither is known (sorted last)."""
    import re
    m = re.match(r"\s*([1-5])\b", str(priority)) if priority is not None and not pd.isna(priority) else None
    if m:
        return int(m.group(1))
    try:
        return PRIORITY_MATRIX[(int(impact), int(urgency))]
    except (KeyError, TypeError, ValueError):
        return 9


def add_itsm_fields(df: pd.DataFrame, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """ITSM fields used for ordering, all from the ticket's own data (none from sentiment):
    priority_rank (1 = Critical), sla_due_at = opened_at + sla_hours, and sla_over_hours = hours past the SLA
    (negative = time left): for open tickets measured at `now` (default: the newest timestamp in the data, because
    the demo data is historical), for resolved tickets at resolution."""
    df = df.copy()
    df["priority_rank"] = [priority_rank(p, i, u) for p, i, u in
                           zip(df["priority"], df.get("impact", pd.Series(index=df.index, dtype=float)),
                               df.get("urgency", pd.Series(index=df.index, dtype=float)))]
    if now is None:
        stamps = [df[c].max() for c in ("opened_at", "resolved_at", "closed_at", "customer_comment_at") if c in df]
        now = max(x for x in stamps if pd.notna(x))
    df["sla_due_at"] = df["opened_at"] + pd.to_timedelta(df["sla_hours"], unit="h")
    end = df["resolved_at"].where(df["resolved_at"].notna(), now) if "resolved_at" in df else now
    df["sla_over_hours"] = (end - df["sla_due_at"]).dt.total_seconds() / 3600
    return df


SORT_MODES = {
    # label -> (columns, ascending). Every mode ends with the ticket number so ties are always broken the same way.
    "Follow-up order": (["is_open", "priority_rank", "sla_breached", "sla_over_hours", "severity",
                         "dissatisfaction_score", "number"], [False, True, False, False, False, False, True]),
    "ITSM priority (P1 first)": (["priority_rank", "is_open", "sla_breached", "sla_over_hours", "number"],
                                 [True, False, False, False, True]),
    "Customer dissatisfaction": (["severity", "dissatisfaction_score", "p_negative", "priority_rank", "number"],
                                 [False, False, False, True, True]),
    "Newest first": (["opened_at", "number"], [False, False]),
    "Oldest first": (["opened_at", "number"], [True, True]),
}
SORT_HELP = ("Follow-up order: open tickets first, then ITSM priority (P1 Critical first), then SLA breached, then "
             "longest past its SLA; customer dissatisfaction only breaks remaining ties. ITSM priority comes from "
             "impact x urgency set by the service desk; dissatisfaction is the model's reading of the customer's "
             "words. The two are kept separate.")


def sort_tickets(df: pd.DataFrame, mode: str = "Follow-up order") -> pd.DataFrame:
    """Order tickets by one of SORT_MODES. Deterministic for any input (final tie-break: ticket number)."""
    by, asc = SORT_MODES[mode]
    d = df.assign(severity=df["sentiment"].map(SENTIMENT_SEVERITY).fillna(-1),
                  sla_breached=df["sla_breached"].fillna(False).astype(bool))
    if "priority_rank" not in d:
        d = add_itsm_fields(d)
    return d.sort_values(by, ascending=asc, kind="mergesort", na_position="last").drop(columns="severity")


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


# ---------------------------------------------------------------- recurring issue groups
GROUPING_METHOD = "tfidf-average-linkage-v2"
# Spelling variants that mean the same thing in IT support text. Only orthographic/inflectional variants are merged:
# no topic knowledge is encoded, so unrelated issues are never forced together by this list.
_VARIANTS = [
    (r"\bwi[\s-]?fi\b", "wifi"), (r"\be[\s-]?mails?\b", "email"), (r"\b(?:log|sign)[\s-]?(?:in|on)s?\b", "login"),
    (r"\blogins?\b", "login"), (r"\bpass[\s-]?words?\b", "password"), (r"\bdisconnect(?:s|ed|ing)?\b", "disconnect"),
    (r"\bdrop(?:s|ped|ping)?\b", "drop"), (r"\binstall(?:s|ed|ing|ation|ations)?\b", "install"),
    (r"\bprint(?:s|ed|ing)?\b", "print"), (r"\bprinters?\b", "printer"),
]
_AUTO_RANGE = (0.60, 0.96, 0.01)   # cosine-distance thresholds searched for the most stable grouping


def normalise_issue_text(summary: str | None, description: str | None) -> str:
    """Text used for grouping: the summary counts twice (it names the problem; descriptions add circumstances such
    as places and app names that recur across unrelated issues), lower-cased, spelling variants merged, letters only
    (numbers like "10 minutes" or "floor 3" say nothing about the problem)."""
    import re
    s = (summary or "").strip()
    t = f"{s} {s} {description or ''}".lower()
    for pattern, repl in _VARIANTS:
        t = re.sub(pattern, repl, t)
    return re.sub(r"[^a-z]+", " ", t).strip()


def _issue_vectors(texts: list[str]):
    """TF-IDF (1-2 grams, English stop words, sublinear tf), L2-normalised dense rows, and the vocabulary."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    n = len(texts)
    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True,
                          min_df=3 if n >= 200 else 1, max_df=0.3 if n >= 200 else 1.0)
    X = vec.fit_transform(texts).toarray()
    norms = np.linalg.norm(X, axis=1, keepdims=True)
    return X / np.where(norms == 0, 1, norms), np.array(vec.get_feature_names_out())


def _stable_threshold(Z, n: int) -> tuple[float, int]:
    """Unsupervised choice of the cut: the middle of the longest run of thresholds that give the same number of
    groups (at least 2, at most n // 5). A grouping that does not change over a wide range of cut-offs reflects real
    gaps between groups of tickets, not an arbitrary setting. Ties go to the run with more groups."""
    from scipy.cluster.hierarchy import fcluster
    lo, hi, step = _AUTO_RANGE
    grid = np.round(np.arange(lo, hi + 1e-9, step), 4)
    counts = [int(fcluster(Z, t, criterion="distance").max()) for t in grid]
    best, start = None, 0
    for i in range(1, len(grid) + 1):
        if i == len(grid) or counts[i] != counts[start]:
            k = counts[start]
            if 2 <= k <= max(2, n // 5):
                cand = (i - start, k, float(grid[(start + i - 1) // 2]))
                if best is None or cand[:2] > best[:2]:
                    best = cand
            start = i
    if best is None:                   # tiny or degenerate input: fall back to the middle of the range
        t = float(grid[len(grid) // 2])
        return t, int(fcluster(Z, t, criterion="distance").max())
    return best[2], best[1]


def recurring_issues(df: pd.DataFrame, n_clusters: int | None = None) -> tuple[pd.DataFrame, pd.Series]:
    """Group tickets that describe the same problem.

    Method (v2): TF-IDF on normalised summary + description, then average-linkage hierarchical clustering on cosine
    distance. Deterministic (no random seed), so the same data always gives the same groups. `n_clusters=None` cuts
    the tree at the most stable threshold (see _stable_threshold); an integer asks for that many groups instead.
    Groups are numbered 1..k by size (largest first; ties by earliest ticket number), so numbers are reproducible.

    Returns (summary, label per ticket). summary.attrs holds the method, threshold and group count.
    """
    from scipy.cluster.hierarchy import fcluster, linkage

    texts = [normalise_issue_text(a, b) for a, b in zip(df["short_description"], df["description"])]
    X, terms = _issue_vectors(texts)
    Z = linkage(X, method="average", metric="cosine")
    if n_clusters is None:
        threshold, _ = _stable_threshold(Z, len(df))
        raw = fcluster(Z, threshold, criterion="distance")
    else:
        threshold = None
        raw = fcluster(Z, max(1, min(int(n_clusters), len(df))), criterion="maxclust")

    # deterministic numbering: by size, then by the earliest ticket number in the group
    first = pd.Series(df["number"].values).groupby(raw).min()
    size = pd.Series(raw).value_counts()
    order = sorted(size.index, key=lambda c: (-size[c], first[c]))
    renum = {c: i + 1 for i, c in enumerate(order)}
    labels = pd.Series([renum[c] for c in raw], index=df.index, name="cluster")

    rows = []
    for c in range(1, len(order) + 1):
        mask = (labels == c).values
        members = df[mask]
        centre = X[mask].mean(axis=0)
        top = [t for t in terms[np.argsort(centre)[::-1]] if centre[np.where(terms == t)[0][0]] > 0][:12]
        words = []
        for t in top:                  # drop unigrams already covered by a chosen bigram, and vice versa
            if not any(t in w.split() or w in t.split() for w in words):
                words.append(t)
        medoid = int(np.argmax(X[mask] @ centre))   # the member most similar to the group centre
        rows.append({
            "cluster": c, "top_terms": ", ".join(words[:6]), "tickets": int(mask.sum()),
            "with_feedback": int(members["has_feedback"].sum()) if "has_feedback" in members else int(mask.sum()),
            "main_category": members["category"].mode().iat[0],
            "dissatisfied_share": members["is_dissatisfied"].mean() if members["is_dissatisfied"].notna().any()
            else float("nan"),
            "highly_unsatisfied": int((members["sentiment"] == "highly_unsatisfied").sum()),
            "reopened": int((members["reopen_count"] > 0).sum()),
            "peak_week": members["week"].value_counts().idxmax(),
            "peak_week_tickets": int(members["week"].value_counts().max()),
            "example": members["short_description"].iloc[medoid],
            "example_number": members["number"].iloc[medoid],
            "cohesion": float((X[mask] @ (centre / (np.linalg.norm(centre) or 1))).mean()),
        })
    summary = pd.DataFrame(rows)
    summary.attrs.update({"method": GROUPING_METHOD, "threshold": threshold, "groups": len(order)})
    return summary, labels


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
