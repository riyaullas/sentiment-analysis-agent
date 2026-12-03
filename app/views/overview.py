import plotly.express as px
import streamlit as st

import ui
from common import DEMO_BANNER, tickets
from sentiment_agent.analytics import queries as Q

st.title("Ticket sentiment overview")
st.info(DEMO_BANNER, icon=":material/info:")
df = tickets()
k = Q.kpis(df)
c = st.columns(5)
c[0].metric("Tickets", f"{k['tickets']:,}")
c[1].metric("Dissatisfied", f"{k['dissatisfied_share']:.0%}", help="Negative + highly unsatisfied")
c[2].metric("Highly unsatisfied", k["highly_unsatisfied"], help="Rule layer on top of negative predictions")
c[3].metric("Open & highly unsat.", k["open_highly_unsatisfied"],
            help="Open tickets predicted highly unsatisfied")
c[4].metric("SLA breach rate", f"{k['sla_breach_rate']:.0%}")

colors = ui.sentiment_colors()
order = {"Sentiment": ui.SENTIMENT_LABEL_ORDER}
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
                         title="Dissatisfaction vs SLA & reopens (association, n on bars)",
                         labels={"segment": "Segment", "dissatisfied_share": "Dissatisfied", "tickets": "Tickets"},
                         color_discrete_sequence=[ui.palette()["accent"]])
                  .update_layout(yaxis_tickformat=".0%"),
                  y="Dissatisfied", legend=False), b)
