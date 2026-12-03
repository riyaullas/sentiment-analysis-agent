import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import clusters, tickets

ui.page_header("Recurring issues",
               "Groups of tickets with similar wording, which may point to the same underlying problem.",
               source="synthetic")
df = tickets()
with st.expander("How the groups are made, and what they are not", icon=":material/help:"):
    st.markdown("Tickets are grouped by the similarity of their summary and description (TF-IDF + k-means). "
                "A group is a **lead for investigation, not a verified root cause**: the keywords describe what the "
                "tickets have in common, and a problem manager must confirm the cause.  \n"
                "**Flags:** *High volume* means the group is in the top quarter by size. *High dissatisfaction* "
                "means a dissatisfied share at least 10 points above all tickets. *Sharp peak* means at least 40% "
                "of the group's tickets arrived in a single week.")
    n = st.slider("Number of groups (advanced)", 6, 20, 12,
                  help="More groups give narrower, smaller themes; fewer give broader ones.")
summary, labels = clusters(n)
overall = float(df["is_dissatisfied"].mean())
s = summary.copy()
s["peak_share"] = s["peak_week_tickets"] / s["tickets"]
vol_cut = s["tickets"].quantile(0.75)


def flags(r) -> list[str]:
    out = []
    if r["tickets"] >= vol_cut:
        out.append(":violet-badge[High volume]")
    if r["dissatisfied_share"] >= overall + 0.10:
        out.append(":red-badge[High dissatisfaction]")
    if r["peak_share"] >= 0.40:
        out.append(":orange-badge[Sharp peak]")
    return out


s["flags"] = s.apply(flags, axis=1)
s["n_flags"] = s["flags"].map(len)
# Representative example: the most common summary in the group (the first ticket can be an outlier).
by_cluster = df.assign(cluster=labels.values)
typical = by_cluster.groupby("cluster")["short_description"].agg(lambda x: x.value_counts().index[0])
s["typical"] = s["cluster"].map(typical)
largest = s.sort_values("tickets", ascending=False).iloc[0]
worst = s.sort_values("dissatisfied_share", ascending=False).iloc[0]
ui.kpi_row([
    {"label": "Issue groups", "value": f"{len(s)}", "context": f"from {len(df):,} tickets", "tone": "accent"},
    {"label": "Flagged groups", "value": f"{int((s['n_flags'] > 0).sum())}", "context": "at least one flag",
     "tone": "negative"},
    {"label": "Largest group", "value": f"{int(largest['tickets']):,}", "context": largest["top_terms"].split(",")[0],
     "tone": "accent", "help": f"Group #{int(largest['cluster'])}: {largest['top_terms']}"},
    {"label": "Most dissatisfied", "value": f"{worst['dissatisfied_share']:.0%}",
     "context": worst["top_terms"].split(",")[0], "tone": "highly",
     "help": f"Group #{int(worst['cluster'])}: {worst['top_terms']}"},
], key="recurring")

# ---------------------------------------------------------------- groups worth a look
ui.section("Worth a look", "Groups with the most flags, then the most tickets. Suggested by text similarity only.")
top = s.sort_values(["n_flags", "tickets"], ascending=[False, False]).head(3)
for col, (_, r) in zip(st.columns(3, gap="medium"), top.iterrows()):
    with ui.card(f"lead-{int(r['cluster'])}", f"#{int(r['cluster'])} · {r['top_terms'].split(',')[0].strip()}",
                 r["top_terms"], container=col):
        st.markdown(" ".join(r["flags"]) or ":gray-badge[No flags]")
        ui.detail_list([("Tickets", f"{int(r['tickets']):,}"), ("Dissatisfied", f"{r['dissatisfied_share']:.0%}"),
                        ("Main category", r["main_category"]),
                        ("Peak week", f"{pd.to_datetime(r['peak_week']):%d %b %Y} ({int(r['peak_week_tickets'])})"),
                        ("Typical ticket", r["typical"])], stacked=True)

# ---------------------------------------------------------------- all groups
table = pd.DataFrame({
    "Group": s["cluster"].map(lambda c: f"#{c}"), "Keywords": s["top_terms"], "Tickets": s["tickets"],
    "Main category": s["main_category"], "Dissatisfied": (s["dissatisfied_share"] * 100).round(0),
    "Highly unsatisfied": s["highly_unsatisfied"], "Reopened": s["reopened"],
    "Peak week": pd.to_datetime(s["peak_week"]).dt.date,
    "Flags": s["flags"].map(lambda f: ", ".join(x.split("[")[1].rstrip("]") for x in f) or "—"),
})
with ui.card("all", "All groups", "Sorted by size. The bar shows the share of each group's tickets that are "
                                  f"dissatisfied (all tickets: {overall:.0%})."):
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={
                     "Group": st.column_config.TextColumn(width=70, pinned=True),
                     "Keywords": st.column_config.TextColumn(width=330),
                     "Tickets": st.column_config.NumberColumn(width=75),
                     "Dissatisfied": st.column_config.ProgressColumn(format="%d%%", min_value=0, max_value=100,
                                                                     width=120),
                     "Highly unsatisfied": st.column_config.NumberColumn(width=135),
                     "Reopened": st.column_config.NumberColumn(width=85),
                     "Peak week": st.column_config.DateColumn(format="DD MMM YYYY", width=110),
                     "Flags": st.column_config.TextColumn(width=240),
                 })

# ---------------------------------------------------------------- inspect one group
ui.section("Inspect a group")
pick = st.selectbox("Group", s.sort_values("tickets", ascending=False)["cluster"].tolist(),
                    format_func=lambda c: f"#{c} — {s.set_index('cluster').loc[c, 'top_terms']}")
sub = df.assign(cluster=labels.values)
sub = sub[sub["cluster"] == pick]
colors = ui.sentiment_colors()
a, b = st.columns([3, 2], gap="medium")
wk = sub.groupby(["week", "sentiment"]).size().reset_index(name="tickets")
wk["Sentiment"] = wk["sentiment"].map(ui.pretty)
fig = px.bar(wk, x="week", y="tickets", color="Sentiment", color_discrete_map=colors,
             category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER}, labels={"week": "Week", "tickets": "Tickets"})
ui.chart_card("group-weekly", f"Group #{pick}: tickets per week",
              f"{len(sub):,} tickets. A tall single week suggests an incident rather than a slow-burning problem.",
              ui.style(fig, y="Tickets", height=300).update_layout(barmode="stack"), container=a)
cat = sub["category"].value_counts().reset_index()
cat.columns = ["Category", "Tickets"]
fig = px.bar(cat, x="Tickets", y="Category", orientation="h", text="Tickets",
             color_discrete_sequence=[ui.palette()["accent"]])
ui.chart_card("group-category", "Category breakdown",
              "The ServiceNow category of the tickets in this group.",
              ui.style(fig, legend=False, height=300).update_traces(textposition="outside", cliponaxis=False)
              .update_yaxes(categoryorder="total ascending"), container=b)
with ui.card("group-tickets", "Tickets in this group", "Up to 50, newest first."):
    t = sub.sort_values("opened_at", ascending=False).head(50)
    st.dataframe(pd.DataFrame({"Ticket": t["number"], "Opened": t["opened_at"], "Summary": t["short_description"],
                               "Sentiment": t["sentiment"].map(ui.pretty),
                               "Customer comment": t["customer_comment"].fillna("—")}),
                 hide_index=True, width="stretch",
                 column_config={"Ticket": st.column_config.TextColumn(width=100, pinned=True),
                                "Opened": st.column_config.DatetimeColumn(format="DD MMM YYYY", width=105),
                                "Summary": st.column_config.TextColumn(width=230),
                                "Sentiment": st.column_config.TextColumn(width=135),
                                "Customer comment": st.column_config.TextColumn(width=520)})
