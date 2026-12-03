import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import clusters, tickets

ui.page_header("Recurring issues", "Groups of similar tickets that point to the same underlying problem.",
               source="synthetic")
df = tickets()
with st.expander("How are the groups made?", icon=":material/help:"):
    st.markdown("Tickets are grouped by text similarity of their summary and description (TF-IDF + k-means). "
                "Groups with high volume, high dissatisfaction or a sharp weekly peak suggest a recurring incident "
                "worth a problem record. The groups are unsupervised: their keywords describe them, they are not "
                "predefined categories.")
    n = st.slider("Number of groups", 6, 20, 12)
summary, labels = clusters(n)

top = summary.sort_values("tickets", ascending=False).iloc[0]
worst = summary.sort_values("dissatisfied_share", ascending=False).iloc[0]
ui.kpi_row([
    {"label": "Issue groups", "value": f"{len(summary)}", "context": f"from {len(df):,} tickets"},
    {"label": "Largest group", "value": f"{int(top['tickets']):,}", "context": top["top_terms"].split(",")[0],
     "help": f"Group #{int(top['cluster'])}: {top['top_terms']}"},
    {"label": "Most dissatisfied group", "value": f"{worst['dissatisfied_share']:.0%}",
     "context": worst["top_terms"].split(",")[0], "help": f"Group #{int(worst['cluster'])}: {worst['top_terms']}",
     "width": 230},
])

ui.section("All groups")
show = summary.copy()
show["peak_week"] = pd.to_datetime(show["peak_week"]).dt.date
st.dataframe(ui.for_display(show), width="stretch", hide_index=True,
             column_config={"Dissatisfied": st.column_config.ProgressColumn(format="percent",
                                                                            min_value=0, max_value=1)})

ui.section("Inspect a group")
df = df.assign(cluster=labels.values)
pick = st.selectbox("Group", summary["cluster"].tolist(),
                    format_func=lambda c: f"#{c} — {summary.set_index('cluster').loc[c, 'top_terms']}")
sub = df[df["cluster"] == pick]
wk = sub.groupby(["week", "sentiment"]).size().reset_index(name="tickets")
wk["Sentiment"] = wk["sentiment"].map(ui.pretty)
ui.chart(ui.style(px.bar(wk, x="week", y="tickets", color="Sentiment", color_discrete_map=ui.sentiment_colors(),
                         category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER},
                         labels={"week": "Week", "tickets": "Tickets"},
                         title=f"Group #{pick}: weekly volume ({len(sub):,} tickets)"),
                  y="Tickets"))
st.dataframe(ui.for_display(sub[["number", "opened_at", "short_description", "sentiment", "customer_comment"]]
                            .head(50)),
             width="stretch", hide_index=True,
             column_config={"Opened": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm")})
