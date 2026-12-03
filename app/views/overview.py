import plotly.express as px
import streamlit as st

import ui
from common import tickets
from sentiment_agent.analytics import queries as Q

ui.page_header("Overview", "How customers feel about IT support, across all demo tickets.", source="synthetic",
               badges=(ui.PREDICTION_BADGE,))
df = tickets()
k = Q.kpis(df)
ui.kpi_row([
    {"label": "Tickets", "value": f"{k['tickets']:,}", "context": f"{k['open']:,} still open",
     "help": "All demo tickets in the period."},
    {"label": "Dissatisfied", "value": f"{k['dissatisfied_share']:.0%}", "context": "negative + highly unsat.",
     "help": "Share of tickets predicted negative or highly unsatisfied."},
    {"label": "Highly unsatisfied", "value": f"{k['highly_unsatisfied']:,}",
     "context": f"{k['highly_unsatisfied'] / max(1, k['tickets']):.0%} of tickets",
     "help": "Rule layer on top of negative predictions."},
    {"label": "Open & highly unsat.", "value": f"{k['open_highly_unsatisfied']:,}", "context": "need attention",
     "help": "Open tickets predicted highly unsatisfied."},
    {"label": "SLA breach rate", "value": f"{k['sla_breach_rate']:.0%}", "context": "of all tickets",
     "help": "Share of tickets that breached their SLA."},
])

colors = ui.sentiment_colors()
order = {"Sentiment": ui.SENTIMENT_LABEL_ORDER}
ui.section("Sentiment")
left, right = st.columns(2)
dist = Q.sentiment_distribution(df)
dist["Sentiment"] = dist["sentiment"].map(ui.pretty)
ui.chart(ui.style(px.bar(dist, x="Sentiment", y="count", color="Sentiment", color_discrete_map=colors,
                         category_orders=order, text=dist["share"].map("{:.0%}".format),
                         title="Sentiment distribution"),
                  y="Tickets", legend=False), left)

by_cat = Q.sentiment_distribution(df, by="category").reset_index()
long = by_cat.melt(id_vars=["category"], value_vars=Q.SENTIMENT_ORDER, var_name="sentiment", value_name="n")
long["Sentiment"] = long["sentiment"].map(ui.pretty)
ui.chart(ui.style(px.bar(long, y="category", x="n", color="Sentiment", orientation="h",
                         color_discrete_map=colors, title="Sentiment by category",
                         labels={"category": "Category", "n": "Tickets"},
                         category_orders={"category": by_cat["category"].tolist(), **order}),
                  x="Tickets"), right)

ui.section("Operations", "Associations only: these charts do not show cause and effect.")
a, b = st.columns(2)
pri = Q.sentiment_distribution(df, by="priority").reset_index().sort_values("priority")
ui.chart(ui.style(px.bar(pri, x="priority", y="dissatisfied_share", title="Dissatisfied share by priority",
                         labels={"priority": "Priority", "dissatisfied_share": "Dissatisfied"},
                         color_discrete_sequence=[ui.palette()["accent"]])
                  .update_layout(yaxis_tickformat=".0%"),
                  y="Dissatisfied", legend=False), a)
ops = Q.sentiment_vs_operations(df)
ops["segment"] = ops.apply(lambda r: f"SLA {'breached' if r.sla else 'met'}<br>"
                                     f"{'reopened' if r.reopened else 'not reopened'}", axis=1)
ui.chart(ui.style(px.bar(ops, x="segment", y="dissatisfied_share", text="tickets",
                         title="Dissatisfaction vs SLA & reopens (n on bars)",
                         labels={"segment": "Segment", "dissatisfied_share": "Dissatisfied", "tickets": "Tickets"},
                         color_discrete_sequence=[ui.palette()["accent"]])
                  .update_layout(yaxis_tickformat=".0%"),
                  y="Dissatisfied", legend=False), b)
