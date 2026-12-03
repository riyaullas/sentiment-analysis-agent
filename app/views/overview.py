import plotly.express as px
import streamlit as st

import ui
from common import tickets
from sentiment_agent.analytics import insights as I
from sentiment_agent.analytics import queries as Q

ui.page_header("Overview", "Executive summary of customer sentiment across all demo IT-support tickets.",
               source="synthetic", badges=(ui.PREDICTION_BADGE,))
df = tickets()
k = Q.kpis(df)
n = max(1, k["tickets"])
share = df["sentiment"].value_counts().reindex(Q.SENTIMENT_ORDER, fill_value=0)
colors = ui.sentiment_colors()
pal = ui.palette()

# ---------------------------------------------------------------- KPIs
ui.kpi_row([
    {"label": "Tickets", "value": f"{k['tickets']:,}", "context": "Jun – Nov 2026", "tone": "accent",
     "help": "All demo tickets opened in the period."},
    {"label": "Open tickets", "value": f"{k['open']:,}", "context": f"{k['open'] / n:.0%} of all", "tone": "accent",
     "help": "State New, In Progress or On Hold."},
    {"label": "SLA breach rate", "value": f"{k['sla_breach_rate']:.0%}",
     "context": f"{int(df['sla_breached'].sum()):,} tickets", "tone": "accent",
     "help": "Share of tickets resolved (or still open) beyond their SLA target."},
    {"label": "Open & highly unsat.", "value": f"{k['open_highly_unsatisfied']:,}", "context": "need attention",
     "tone": "highly", "help": "Open tickets whose latest customer feedback is predicted highly unsatisfied."},
], key="service")
ui.kpi_row([
    {"label": "Positive", "value": f"{share['positive'] / n:.0%}", "context": f"{share['positive']:,} tickets",
     "tone": "positive"},
    {"label": "Neutral", "value": f"{share['neutral'] / n:.0%}", "context": f"{share['neutral']:,} tickets",
     "tone": "neutral"},
    {"label": "Negative", "value": f"{share['negative'] / n:.0%}", "context": f"{share['negative']:,} tickets",
     "tone": "negative"},
    {"label": "Highly unsatisfied", "value": f"{share['highly_unsatisfied'] / n:.0%}",
     "context": f"{share['highly_unsatisfied']:,} tickets", "tone": "highly",
     "help": "Negative predictions with at least 2 dissatisfaction signals (rule layer v1.1)."},
], key="sentiment")

# ---------------------------------------------------------------- insights + weekly trend
left, right = st.columns([2, 3], gap="medium")
with ui.card("insights", "Key findings", "Computed from the demo data. Associations, not causes.",
             accent=True, container=left):
    ui.insights([i["text"] for i in I.overview_insights(df)])

weekly = Q.weekly_trend(df)
long = weekly.melt(id_vars="week", value_vars=Q.SENTIMENT_ORDER, var_name="sentiment", value_name="tickets")
long["Sentiment"] = long["sentiment"].map(ui.pretty)
fig = px.bar(long, x="week", y="tickets", color="Sentiment", color_discrete_map=colors,
             category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER}, labels={"week": "Week", "tickets": "Tickets"})
fig.update_traces(hovertemplate="%{x|%d %b %Y}<br>%{fullData.name}: %{y}<extra></extra>")
ui.chart_card("weekly", "Weekly tickets by sentiment",
              "Tickets opened per week, split by the sentiment of their latest customer feedback. "
              "The three tall weeks are the injected incident waves (VPN, Outlook, SAP).",
              ui.style(fig, y="Tickets", height=320).update_layout(barmode="stack", bargap=0.15), container=right)

# ---------------------------------------------------------------- distribution + category
a, b = st.columns([2, 3], gap="medium")
dist = Q.sentiment_distribution(df)
dist["Sentiment"] = dist["sentiment"].map(ui.pretty)
fig = px.bar(dist, x="count", y="Sentiment", orientation="h", color="Sentiment", color_discrete_map=colors,
             category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER[::-1]},
             text=dist.apply(lambda r: f"{r['share']:.0%}  ({r['count']:,})", axis=1))
fig.update_traces(textposition="outside", cliponaxis=False,
                  hovertemplate="%{y}: %{x:,} tickets<extra></extra>")
ui.chart_card("dist", "Sentiment distribution", "Share of all 1,000 tickets in each predicted category.",
              ui.style(fig, legend=False, height=300).update_xaxes(visible=False, range=[0, dist["count"].max() * 1.45]),
              container=a)

by_cat = I.group_table(df, "category").sort_values("dissatisfied_share", ascending=False)  # most dissatisfied on top
cat_counts = Q.sentiment_distribution(df, by="category").reset_index()
long = cat_counts.melt(id_vars="category", value_vars=Q.SENTIMENT_ORDER, var_name="sentiment", value_name="n")
long = long.merge(cat_counts[["category", "total"]], on="category")
long["share"] = long["n"] / long["total"]
long["Sentiment"] = long["sentiment"].map(ui.pretty)
fig = px.bar(long, y="category", x="share", color="Sentiment", orientation="h", color_discrete_map=colors,
             category_orders={"category": by_cat["category"].tolist(), "Sentiment": ui.SENTIMENT_LABEL_ORDER},
             labels={"category": "", "share": "Share of tickets"}, custom_data=["n", "total"])
fig.update_traces(hovertemplate="%{y} · %{fullData.name}: %{x:.0%} (%{customdata[0]} of %{customdata[1]})"
                                "<extra></extra>")
ui.chart_card("category", "Sentiment mix by category",
              "Each bar is one category (100%), sorted so the most dissatisfied categories are at the top.",
              ui.style(fig, x=None, height=300).update_layout(barmode="stack").update_xaxes(tickformat=".0%"),
              container=b)

# ---------------------------------------------------------------- assignment groups + operations
c1, c2 = st.columns([3, 2], gap="medium")
groups = I.group_table(df, "assignment_group").sort_values("dissatisfied_share")
fig = px.bar(groups, x="dissatisfied_share", y="assignment_group", orientation="h",
             text=groups.apply(lambda r: f"{r['dissatisfied_share']:.0%} · n={int(r['tickets'])}", axis=1),
             color_discrete_sequence=[pal["accent"]], custom_data=["tickets", "open_highly_unsatisfied"],
             labels={"assignment_group": "", "dissatisfied_share": "Dissatisfied share"})
fig.update_traces(textposition="outside", cliponaxis=False,
                  hovertemplate="%{y}<br>Dissatisfied: %{x:.0%} of %{customdata[0]} tickets<br>"
                                "Open & highly unsatisfied: %{customdata[1]}<extra></extra>")
ui.chart_card("groups", "Dissatisfaction by assignment group",
              "Share of each team's tickets predicted negative or highly unsatisfied (n = tickets).",
              ui.style(fig, legend=False, height=320).update_xaxes(tickformat=".0%", range=[0, 1]), container=c1)

ops = Q.sentiment_vs_operations(df)
ops["segment"] = ops.apply(lambda r: f"SLA {'breached' if r.sla else 'met'}<br>"
                                     f"{'reopened' if r.reopened else 'not reopened'}", axis=1)
fig = px.bar(ops, x="segment", y="dissatisfied_share", text=ops["tickets"].map(lambda v: f"n={v}"),
             color_discrete_sequence=[pal["accent_2"]],
             labels={"segment": "", "dissatisfied_share": "Dissatisfied share"})
fig.update_traces(textposition="outside", cliponaxis=False,
                  hovertemplate="%{x}<br>Dissatisfied: %{y:.0%}<extra></extra>")
ui.chart_card("ops", "SLA and reopens",
              "Dissatisfied share by SLA outcome and reopen status. Association only.",
              ui.style(fig, legend=False, height=320).update_yaxes(tickformat=".0%", range=[0, 1.05]),
              container=c2)
