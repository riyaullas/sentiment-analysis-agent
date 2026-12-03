"""Plain-language summaries of the demo ticket analytics, computed only from the data.

Every statement is descriptive (counts, shares, associations). Nothing here claims causes, and minimum group sizes
keep tiny groups from producing dramatic-looking but meaningless percentages.
"""
from __future__ import annotations

import pandas as pd

from . import queries as Q

MIN_GROUP_N = 30


def group_table(df: pd.DataFrame, by: str) -> pd.DataFrame:
    """Per group: tickets, open tickets, dissatisfied share, highly unsatisfied (total and open)."""
    hu = df["sentiment"] == "highly_unsatisfied"
    g = df.assign(hu=hu, open_hu=hu & df["is_open"]).groupby(by)
    out = pd.DataFrame({
        "tickets": g.size(),
        "open": g["is_open"].sum(),
        "dissatisfied_share": g["is_dissatisfied"].mean(),
        "highly_unsatisfied": g["hu"].sum(),
        "open_highly_unsatisfied": g["open_hu"].sum(),
    })
    return out.sort_values("dissatisfied_share", ascending=False).reset_index()


def monthly_trend(df: pd.DataFrame) -> pd.DataFrame:
    """Like queries.weekly_trend, aggregated by calendar month (presentation only)."""
    m = df.assign(month=df["opened_at"].dt.to_period("M").dt.start_time)
    w = m.groupby(["month", "sentiment"]).size().unstack(fill_value=0).reindex(columns=Q.SENTIMENT_ORDER,
                                                                                fill_value=0)
    w["total"] = w.sum(axis=1)
    w["dissatisfied_share"] = (w["negative"] + w["highly_unsatisfied"]) / w["total"]
    return w.reset_index()


def overview_insights(df: pd.DataFrame) -> list[dict]:
    """Short findings for the Overview. Each item: {'kind', 'text', 'values'}; text uses **bold** for figures."""
    items: list[dict] = []
    overall = float(df["is_dissatisfied"].mean())

    cats = group_table(df, "category")
    cats = cats[cats["tickets"] >= MIN_GROUP_N]
    if not cats.empty:
        top = cats.iloc[0]
        items.append({"kind": "category",
                      "text": f"**{top['category']}** has the highest dissatisfied share: "
                              f"**{top['dissatisfied_share']:.0%}** of {int(top['tickets']):,} tickets "
                              f"(all tickets: {overall:.0%}).",
                      "values": {"category": top["category"], "share": float(top["dissatisfied_share"]),
                                 "n": int(top["tickets"])}})

    groups = group_table(df, "assignment_group").sort_values("open_highly_unsatisfied", ascending=False)
    total_open_hu = int(((df["sentiment"] == "highly_unsatisfied") & df["is_open"]).sum())
    if not groups.empty and groups.iloc[0]["open_highly_unsatisfied"] > 0:
        g = groups.iloc[0]
        items.append({"kind": "attention",
                      "text": f"**{g['assignment_group']}** holds the most open highly unsatisfied tickets: "
                              f"**{int(g['open_highly_unsatisfied'])}** of {total_open_hu}.",
                      "values": {"group": g["assignment_group"], "n": int(g["open_highly_unsatisfied"])}})

    sla = df.groupby(df["sla_breached"].astype(bool))["is_dissatisfied"].agg(["mean", "size"])
    if {True, False} <= set(sla.index) and min(sla["size"]) >= MIN_GROUP_N:
        items.append({"kind": "association",
                      "text": f"Tickets that **breached their SLA** were dissatisfied **{sla.loc[True, 'mean']:.0%}** "
                              f"of the time (n={int(sla.loc[True, 'size']):,}), versus {sla.loc[False, 'mean']:.0%} "
                              f"when the SLA was met (n={int(sla.loc[False, 'size']):,}). An association, not a cause.",
                      "values": {"breached": float(sla.loc[True, "mean"]), "met": float(sla.loc[False, "mean"])}})

    weekly = Q.weekly_trend(df)
    an = Q.anomalies(weekly)
    if not an.empty:
        worst = an.sort_values("robust_z", ascending=False).iloc[0]
        items.append({"kind": "anomaly",
                      "text": f"**{len(an)}** week{'s' if len(an) != 1 else ''} had unusually many dissatisfied "
                              f"tickets; the largest was the week of **{worst['week']:%d %b %Y}** "
                              f"({int(worst['dissatisfied'])} of {int(worst['total'])} tickets).",
                      "values": {"weeks": int(len(an)), "week": worst["week"]}})

    reopened = df["reopen_count"] > 0
    if reopened.sum() >= MIN_GROUP_N:
        items.append({"kind": "association",
                      "text": f"**Reopened** tickets were dissatisfied **{df.loc[reopened, 'is_dissatisfied'].mean():.0%}** "
                              f"of the time (n={int(reopened.sum()):,}), versus "
                              f"{df.loc[~reopened, 'is_dissatisfied'].mean():.0%} for the rest.",
                      "values": {"reopened": float(df.loc[reopened, "is_dissatisfied"].mean())}})
    return items
