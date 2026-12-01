"""Sentiment Analysis Agent — Streamlit web application.

Run locally:   streamlit run app/streamlit_app.py
Production:    see docs/DEPLOYMENT.md (Docker on Render, custom domain, HTTPS)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from sentiment_agent import __version__  # noqa: E402
from sentiment_agent.analytics import queries as Q  # noqa: E402
from sentiment_agent.db.database import Database  # noqa: E402
from sentiment_agent.logging_utils import setup_logging  # noqa: E402
from sentiment_agent.runtime import resolve_runtime  # noqa: E402

st.set_page_config(page_title="Sentiment Analysis Agent", page_icon="💬", layout="wide",
                   menu_items={"About": f"Sentiment Analysis Agent v{__version__}"})
setup_logging()

COLORS = {"positive": "#2e9e5b", "neutral": "#8a94a6", "negative": "#e0882a", "highly_unsatisfied": "#c0392b"}
LABEL_NAMES = {"positive": "Positive", "neutral": "Neutral", "negative": "Negative",
               "highly_unsatisfied": "Highly unsatisfied"}
DEMO_BANNER = ("**Demonstration data** — 1,000 synthetic ServiceNow-style tickets generated for this proof of "
               "concept. Sentiment shown is the model's prediction; it is not used to claim real-world accuracy.")


# ---------------------------------------------------------------- data access (cached)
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


def pretty(cat: str) -> str:
    return LABEL_NAMES.get(cat, cat)


def sentiment_badge(cat: str) -> str:
    return f":{ {'positive': 'green', 'neutral': 'gray', 'negative': 'orange', 'highly_unsatisfied': 'red'}.get(cat, 'gray') }[{pretty(cat)}]"


# ---------------------------------------------------------------- pages
def page_overview():
    st.title("Ticket sentiment overview")
    st.info(DEMO_BANNER, icon="ℹ️")
    df = tickets()
    k = Q.kpis(df)
    c = st.columns(5)
    c[0].metric("Tickets", f"{k['tickets']:,}")
    c[1].metric("Dissatisfied (neg. + highly unsat.)", f"{k['dissatisfied_share']:.0%}")
    c[2].metric("Highly unsatisfied", k["highly_unsatisfied"], help="Rule layer on top of negative predictions")
    c[3].metric("Open & highly unsatisfied", k["open_highly_unsatisfied"])
    c[4].metric("SLA breach rate", f"{k['sla_breach_rate']:.0%}")

    left, right = st.columns(2)
    dist = Q.sentiment_distribution(df)
    dist["label"] = dist["sentiment"].map(pretty)
    left.plotly_chart(px.bar(dist, x="label", y="count", color="sentiment", color_discrete_map=COLORS,
                             text=dist["share"].map("{:.0%}".format), title="Sentiment distribution")
                      .update_layout(showlegend=False, xaxis_title=None), width="stretch")
    by_cat = Q.sentiment_distribution(df, by="category").reset_index()
    long = by_cat.melt(id_vars=["category"], value_vars=Q.SENTIMENT_ORDER, var_name="sentiment", value_name="n")
    right.plotly_chart(px.bar(long, y="category", x="n", color="sentiment", orientation="h",
                              color_discrete_map=COLORS, title="Sentiment by category",
                              category_orders={"category": by_cat["category"].tolist(),
                                               "sentiment": Q.SENTIMENT_ORDER})
                       .update_layout(yaxis_title=None, legend_title=None), width="stretch")
    a, b = st.columns(2)
    pri = Q.sentiment_distribution(df, by="priority").reset_index().sort_values("priority")
    a.plotly_chart(px.bar(pri, x="priority", y="dissatisfied_share", title="Dissatisfied share by priority")
                   .update_layout(yaxis_tickformat=".0%", xaxis_title=None), width="stretch")
    ops = Q.sentiment_vs_operations(df)
    ops["segment"] = ops.apply(lambda r: f"SLA {'breached' if r.sla else 'met'} / "
                                         f"{'reopened' if r.reopened else 'not reopened'}", axis=1)
    b.plotly_chart(px.bar(ops, x="segment", y="dissatisfied_share", text="tickets",
                          title="Dissatisfaction vs SLA & reopens (association, n on bars)")
                   .update_layout(yaxis_tickformat=".0%", xaxis_title=None), width="stretch")


def page_tracker():
    st.title("Dissatisfaction tracker")
    st.info(DEMO_BANNER, icon="ℹ️")
    df = tickets()
    c = st.columns(3)
    cats = c[0].multiselect("Sentiment", ["highly_unsatisfied", "negative"], default=["highly_unsatisfied"],
                            format_func=pretty)
    only_open = c[1].toggle("Open tickets only", value=False)
    groups = c[2].multiselect("Assignment group", sorted(df["assignment_group"].dropna().unique()))
    view = df[df["sentiment"].isin(cats)]
    if only_open:
        view = view[view["is_open"]]
    if groups:
        view = view[view["assignment_group"].isin(groups)]
    view = view.sort_values(["dissatisfaction_score", "p_negative", "opened_at"], ascending=[False, False, False])
    st.caption(f"{len(view)} tickets — sorted by number of dissatisfaction signals, then negativity.")
    st.dataframe(view[["number", "opened_at", "priority", "state", "category", "assignment_group", "sentiment",
                       "dissatisfaction_score", "reasons", "customer_comment"]]
                 .rename(columns={"dissatisfaction_score": "signals"}),
                 width="stretch", hide_index=True,
                 column_config={"customer_comment": st.column_config.TextColumn(width="large"),
                                "opened_at": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm")})
    st.download_button("Download as CSV", view.to_csv(index=False).encode(), "dissatisfied_tickets.csv",
                       "text/csv")
    with st.expander("How is 'highly unsatisfied' decided?"):
        st.markdown(
            "The pretrained model outputs *positive / neutral / negative*. A ticket the model calls **negative** "
            "is escalated to **highly unsatisfied** when at least two transparent signals fire: very strong "
            "negativity (p ≥ 0.85), profanity, escalation/complaint language, repeated-contact language, urgency, "
            "shouting (caps) or repeated exclamation marks. The `reasons` column shows which signals fired. "
            "This rule layer is a hypothesis under evaluation against human-labelled real data.")


def page_recurring():
    st.title("Recurring issues")
    st.info(DEMO_BANNER, icon="ℹ️")
    df = tickets()
    n = st.slider("Number of issue clusters", 6, 20, 12)
    summary, labels = clusters(n)
    st.caption("Tickets grouped by TF-IDF text similarity (k-means). Clusters with high volume, high "
               "dissatisfaction or a sharp weekly peak indicate recurring incidents worth a problem record.")
    show = summary.copy()
    show["peak_week"] = pd.to_datetime(show["peak_week"]).dt.date
    st.dataframe(show, width="stretch", hide_index=True,
                 column_config={"dissatisfied_share": st.column_config.ProgressColumn(format="%.0f%%",
                                                                                         min_value=0, max_value=1)})
    df = df.assign(cluster=labels.values)
    pick = st.selectbox("Inspect cluster", summary["cluster"].tolist(),
                        format_func=lambda c: f"#{c} — {summary.set_index('cluster').loc[c, 'top_terms']}")
    sub = df[df["cluster"] == pick]
    wk = sub.groupby(["week", "sentiment"]).size().reset_index(name="tickets")
    st.plotly_chart(px.bar(wk, x="week", y="tickets", color="sentiment", color_discrete_map=COLORS,
                           title=f"Cluster #{pick}: weekly volume"), width="stretch")
    st.dataframe(sub[["number", "opened_at", "short_description", "sentiment", "customer_comment"]].head(50),
                 width="stretch", hide_index=True)


def page_trends():
    st.title("Trends & anomalies")
    st.info(DEMO_BANNER, icon="ℹ️")
    df = tickets()
    weekly = Q.weekly_trend(df)
    long = weekly.melt(id_vars="week", value_vars=Q.SENTIMENT_ORDER, var_name="sentiment", value_name="tickets")
    st.plotly_chart(px.area(long, x="week", y="tickets", color="sentiment", color_discrete_map=COLORS,
                            title="Weekly ticket volume by sentiment"), width="stretch")
    fig = px.line(weekly, x="week", y="dissatisfied_share", markers=True, title="Weekly dissatisfied share")
    an = Q.anomalies(weekly)
    if not an.empty:
        fig.add_scatter(x=an["week"], y=an["dissatisfied_share"], mode="markers", name="anomaly",
                        marker=dict(size=14, color="#c0392b", symbol="x"))
    st.plotly_chart(fig.update_layout(yaxis_tickformat=".0%"), width="stretch")
    if an.empty:
        st.success("No anomalous weeks detected (robust z > 2).")
    else:
        st.warning(f"{len(an)} week(s) with unusually many dissatisfied tickets (robust z-score > 2):")
        st.dataframe(an[["week", "total", "dissatisfied", "dissatisfied_share", "robust_z"]], hide_index=True,
                     width="stretch")
    heat = df.groupby(["week", "category"]).size().reset_index(name="tickets")
    st.plotly_chart(px.density_heatmap(heat, x="week", y="category", z="tickets", histfunc="sum",
                                       color_continuous_scale="OrRd", title="Ticket volume heatmap"),
                    width="stretch")


def page_explorer():
    st.title("Ticket explorer")
    st.info(DEMO_BANNER, icon="ℹ️")
    df = tickets()
    c = st.columns(4)
    q = c[0].text_input("Search text / number")
    cat = c[1].multiselect("Category", sorted(df["category"].unique()))
    sen = c[2].multiselect("Sentiment", Q.SENTIMENT_ORDER, format_func=pretty)
    state = c[3].multiselect("State", sorted(df["state"].dropna().unique()))
    v = df
    if q:
        ql = q.lower()
        v = v[v["number"].str.lower().str.contains(ql, regex=False) |
              v["short_description"].str.lower().str.contains(ql, regex=False) |
              v["customer_comment"].fillna("").str.lower().str.contains(ql, regex=False)]
    for col, sel in (("category", cat), ("sentiment", sen), ("state", state)):
        if sel:
            v = v[v[col].isin(sel)]
    st.caption(f"{len(v)} tickets")
    st.dataframe(v[["number", "opened_at", "category", "priority", "state", "short_description", "sentiment",
                    "confidence"]], width="stretch", hide_index=True, height=320)
    if len(v):
        num = st.selectbox("Ticket detail", v["number"].tolist())
        t = v.set_index("number").loc[num]
        a, b = st.columns([3, 2])
        a.subheader(f"{num} · {t['short_description']}")
        a.write(t["description"])
        if isinstance(t["customer_comment"], str):
            a.markdown(f"**Customer comment** ({t['customer_comment_at']}):")
            a.markdown(f"> {t['customer_comment']}")
        b.markdown(f"**Sentiment:** {sentiment_badge(t['sentiment'])}  \n"
                   f"**Model label:** {t['model_label']} (confidence {t['confidence']:.2f})  \n"
                   f"**Signals:** {t['reasons'] or '—'}  \n"
                   f"**Scored field:** {t['sentiment_field']}  \n"
                   f"**Priority:** {t['priority']} · **State:** {t['state']}  \n"
                   f"**Group:** {t['assignment_group']} · **Agent:** {t['assigned_to']}  \n"
                   f"**SLA breached:** {'yes' if t['sla_breached'] else 'no'} · **Reopens:** {t['reopen_count']}")


def page_analyze():
    st.title("Analyse text")
    rt = runtime()
    st.write("Paste customer feedback or a ticket update. One item per line (max 20 lines). "
             "Nothing you enter is stored.")
    if rt.backend_note:
        st.info(rt.backend_note)
    text = st.text_area("Text", height=160, max_chars=rt.max_chars * 20,
                        placeholder="e.g. This is the third time my VPN has failed this week - please escalate!")
    if st.button("Analyse", type="primary"):
        lines = [l.strip()[:rt.max_chars] for l in text.splitlines() if l.strip()][:20]
        if not lines:
            st.warning("Please enter some text.")
            return
        eng = engine()
        res = eng.analyze(lines)
        for r in res:
            with st.container(border=True):
                st.markdown(sentiment_badge(r.category))
                st.text(r.text)   # visitor input is shown as plain text, never rendered as markdown/HTML
                c = st.columns(4)
                c[0].metric("p(negative)", f"{r.p_negative:.2f}")
                c[1].metric("p(neutral)", f"{r.p_neutral:.2f}")
                c[2].metric("p(positive)", f"{r.p_positive:.2f}")
                c[3].metric("Dissatisfaction signals", r.dissatisfaction_score)
                if r.reasons:
                    st.caption("Signals: " + ", ".join(r.reasons))
        st.caption(f"Model: {eng.model_name}. Predictions are not human-verified.")


def page_research():
    st.title("Research: real customer tweets (TWCS)")
    rt = runtime()
    s = rt.json_artifact("twcs_research_summary.json")
    st.warning("Results below are **model predictions** on a random sample of real customer tweets from the "
               "Customer Support on Twitter dataset (2017). They are **not** human-verified labels. "
               "No tweet text is published here (CC BY-NC-SA 4.0 dataset; aggregates only).", icon="⚠️")
    if not s:
        st.error("Research summary not available in this deployment.")
        return
    st.caption(f"Sample: {s['sample']['design']}; n = {s['sample']['n_scored']:,}. Model: "
               f"{(s.get('model') or {}).get('model_name', '?')}.")
    dist = pd.DataFrame(s["distribution"])
    dist["label"] = dist["category"].map(pretty)
    fig = px.bar(dist, x="label", y="share", color="category", color_discrete_map=COLORS,
                 error_y=dist["ci95_high"] - dist["share"], error_y_minus=dist["share"] - dist["ci95_low"],
                 title="Predicted sentiment distribution (95% Wilson CI for sampling error)")
    st.plotly_chart(fig.update_layout(showlegend=False, yaxis_tickformat=".0%", xaxis_title=None),
                    width="stretch")
    br = pd.DataFrame(s["by_brand"])
    n_min = st.slider("Minimum messages per brand", 40, 300, 80, step=20)
    br = br[br["total"] >= n_min].sort_values("dissatisfied_share")
    st.plotly_chart(px.bar(br, x="dissatisfied_share", y="brand", orientation="h", text="total",
                           title="Predicted dissatisfied share by brand (n on bars)")
                    .update_layout(xaxis_tickformat=".0%", yaxis_title=None, height=max(400, 22 * len(br))),
                    width="stretch")
    a, b = st.columns(2)
    sig = pd.Series(s["dissatisfaction_signal_counts"]).sort_values()
    a.plotly_chart(px.bar(sig, orientation="h", title="Dissatisfaction signals fired")
                   .update_layout(showlegend=False, yaxis_title=None, xaxis_title="messages"),
                   width="stretch")
    hr = pd.Series(s["dissatisfied_share_by_hour_utc"]).rename(index=int).sort_index()
    b.plotly_chart(px.line(x=hr.index, y=hr.values, markers=True, title="Dissatisfied share by hour (UTC)")
                   .update_layout(yaxis_tickformat=".0%", xaxis_title="hour", yaxis_title=None),
                   width="stretch")


def page_evaluation():
    st.title("Model evaluation (human-labelled real data)")
    rt = runtime()
    ev = rt.json_artifact("evaluation_latest.json")
    st.markdown("Accuracy is measured **only** on real TWCS customer tweets labelled by humans. Synthetic "
                "demo tickets are never used to claim accuracy.")
    if not ev:
        st.info("**Status: awaiting human labels.** A blinded annotation batch (300 random + 200 enriched "
                "tweets) has been prepared offline. Metrics will appear here once annotation is complete.")
        return
    ag = ev.get("agreement", {})
    st.caption(f"Generated {ev['generated_at']}. Annotators: {', '.join(ag.get('annotators', []))}. "
               f"Gold items: {ag.get('gold_items')}.")
    if ag.get("kappa_4cat") is not None:
        st.metric("Inter-annotator agreement (Cohen's κ, 4 categories)", f"{ag['kappa_4cat']:.2f}")
    for subset, res in ev["results"].items():
        st.subheader(f"Subset: {subset}")
        st.caption(res.get("note", ""))
        c = st.columns(4)
        f4, f3 = res["four_category"], res["three_class_model_only"]
        c[0].metric("Accuracy (4 categories)", f"{f4['accuracy']:.1%}")
        c[1].metric("Macro-F1 (4 categories)", f"{f4['macro_f1']:.2f}")
        c[2].metric("Accuracy (3-class model only)", f"{f3['accuracy']:.1%}")
        c[3].metric("n", f4["n"])
        cm = pd.DataFrame(f4["confusion"], index=[f"human: {pretty(l)}" for l in f4["labels"]],
                          columns=[f"model: {pretty(l)}" for l in f4["labels"]])
        st.plotly_chart(px.imshow(cm, text_auto=True, color_continuous_scale="Blues",
                                  title="Confusion matrix (4 categories)"), width="stretch")


def page_about():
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


PAGES = {
    "Overview": page_overview, "Dissatisfaction tracker": page_tracker, "Recurring issues": page_recurring,
    "Trends & anomalies": page_trends, "Ticket explorer": page_explorer, "Analyse text": page_analyze,
    "Research (real data)": page_research, "Model evaluation": page_evaluation, "About": page_about,
}


def main():
    with st.sidebar:
        st.markdown("## 💬 Sentiment Analysis Agent")
        choice = st.radio("Navigate", list(PAGES), label_visibility="collapsed")
        st.divider()
        st.caption("ITSM sentiment analytics · proof of concept")
    try:
        PAGES[choice]()
    except FileNotFoundError as exc:
        st.error(f"Data not available: {exc}")


main()
