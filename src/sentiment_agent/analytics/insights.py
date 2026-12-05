"""Plain-language summaries of the demo ticket analytics, computed only from the data.

Every statement is descriptive (counts, shares, associations). Nothing here claims causes, and minimum group sizes
keep tiny groups from producing dramatic-looking but meaningless percentages.

Dissatisfaction is customer sentiment, so every dissatisfied share and its n count tickets WITH a customer comment
(`has_feedback`); tickets without one have no customer sentiment (see queries.load_ticket_sentiment).
The demo tickets are synthetic: the generator makes a dissatisfied comment more likely after an SLA breach, a reopen
or on high priority (tickets/generator.py `_tone`). Associations with those fields are therefore built into the
data, and the findings say so instead of presenting them as discoveries.
"""
from __future__ import annotations

import pandas as pd

from . import queries as Q

MIN_GROUP_N = 30


def group_table(df: pd.DataFrame, by: str) -> pd.DataFrame:
    """Per group: tickets, tickets with feedback (the share's denominator), open tickets, dissatisfied share, highly unsatisfied (total and open)."""
    hu = df["sentiment"] == "highly_unsatisfied"
    g = df.assign(hu=hu, open_hu=hu & df["is_open"]).groupby(by)
    out = pd.DataFrame({
        "tickets": g.size(),
        "with_feedback": g["has_feedback"].sum(),
        "open": g["is_open"].sum(),
        "dissatisfied_share": g["is_dissatisfied"].mean(),
        "highly_unsatisfied": g["hu"].sum(),
        "open_highly_unsatisfied": g["open_hu"].sum(),
    })
    return out.sort_values("dissatisfied_share", ascending=False).reset_index()


def monthly_trend(df: pd.DataFrame) -> pd.DataFrame:
    """Like queries.weekly_trend, aggregated by calendar month (presentation only)."""
    m = df.assign(month=df["opened_at"].dt.to_period("M").dt.start_time)
    counts = m.groupby(["month", "sentiment"]).size().unstack(fill_value=0)
    w = counts.reindex(columns=Q.SENTIMENT_ORDER, fill_value=0)
    w["total"] = w.sum(axis=1)                     # tickets with feedback: the share's denominator
    w["all_tickets"] = counts.sum(axis=1)
    w["dissatisfied_share"] = (w["negative"] + w["highly_unsatisfied"]) / w["total"].replace(0, float("nan"))
    return w.reset_index()


def overview_insights(df: pd.DataFrame) -> list[dict]:
    """Short findings for the Overview. Each item: {'kind', 'text', 'values'}; text uses **bold** for figures."""
    items: list[dict] = []
    overall = float(df["is_dissatisfied"].mean())

    cats = group_table(df, "category")
    cats = cats[cats["with_feedback"] >= MIN_GROUP_N]
    if not cats.empty:
        top = cats.iloc[0]
        items.append({"kind": "category",
                      "text": f"**{top['category']}** has the highest dissatisfied share: "
                              f"**{top['dissatisfied_share']:.0%}** of {int(top['with_feedback']):,} tickets with "
                              f"customer feedback (all categories: {overall:.0%}).",
                      "values": {"category": top["category"], "share": float(top["dissatisfied_share"]),
                                 "n": int(top["with_feedback"])}})

    groups = group_table(df, "assignment_group").sort_values("open_highly_unsatisfied", ascending=False)
    total_open_hu = int(((df["sentiment"] == "highly_unsatisfied") & df["is_open"]).sum())
    if not groups.empty and groups.iloc[0]["open_highly_unsatisfied"] > 0:
        g = groups.iloc[0]
        items.append({"kind": "attention",
                      "text": f"**{g['assignment_group']}** holds the most open highly unsatisfied tickets: "
                              f"**{int(g['open_highly_unsatisfied'])}** of {total_open_hu}.",
                      "values": {"group": g["assignment_group"], "n": int(g["open_highly_unsatisfied"])}})

    sla = df.groupby(df["sla_breached"].astype(bool))["is_dissatisfied"].agg(["mean", "count"])
    if {True, False} <= set(sla.index) and min(sla["count"]) >= MIN_GROUP_N:
        items.append({"kind": "association", "built_in": True,
                      "text": f"Tickets that **breached their SLA** were dissatisfied **{sla.loc[True, 'mean']:.0%}** "
                              f"of the time (n={int(sla.loc[True, 'count']):,}), versus {sla.loc[False, 'mean']:.0%} "
                              f"when the SLA was met (n={int(sla.loc[False, 'count']):,}). **Built into the synthetic "
                              f"data**: the generator makes a dissatisfied comment more likely after a breach, so this "
                              f"shows the pipeline recovers it, not a finding about real customers.",
                      "values": {"breached": float(sla.loc[True, "mean"]), "met": float(sla.loc[False, "mean"])}})

    weekly = Q.weekly_trend(df)
    an = Q.anomalies(weekly)
    if not an.empty:
        worst = an.sort_values("robust_z", ascending=False).iloc[0]
        items.append({"kind": "anomaly",
                      "text": f"**{len(an)}** week{'s' if len(an) != 1 else ''} had unusually many dissatisfied "
                              f"tickets; the largest was the week of **{worst['week']:%d %b %Y}** "
                              f"({int(worst['dissatisfied'])} of {int(worst['total'])} tickets with feedback).",
                      "values": {"weeks": int(len(an)), "week": worst["week"]}})

    reopened = df["reopen_count"] > 0
    n_reopened = int(df.loc[reopened, "is_dissatisfied"].count())
    if n_reopened >= MIN_GROUP_N:
        items.append({"kind": "association", "built_in": True,
                      "text": f"**Reopened** tickets were dissatisfied **{df.loc[reopened, 'is_dissatisfied'].mean():.0%}** "
                              f"of the time (n={n_reopened:,}), versus "
                              f"{df.loc[~reopened, 'is_dissatisfied'].mean():.0%} for the rest "
                              f"(n={int(df.loc[~reopened, 'is_dissatisfied'].count()):,}). **Built into the synthetic "
                              f"data** in the same way.",
                      "values": {"reopened": float(df.loc[reopened, "is_dissatisfied"].mean())}})
    return items
