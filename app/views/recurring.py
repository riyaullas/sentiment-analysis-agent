import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import DEMO_BANNER, clusters, tickets

st.title("Recurring issues")
st.info(DEMO_BANNER, icon=":material/info:")
df = tickets()
n = st.slider("Number of issue clusters", 6, 20, 12)
summary, labels = clusters(n)
st.caption("Tickets grouped by TF-IDF text similarity (k-means). Clusters with high volume, high "
           "dissatisfaction or a sharp weekly peak indicate recurring incidents worth a problem record.")
show = summary.copy()
show["peak_week"] = pd.to_datetime(show["peak_week"]).dt.date
st.dataframe(ui.for_display(show), width="stretch", hide_index=True,
             column_config={"Dissatisfied": st.column_config.ProgressColumn(format="percent",
                                                                            min_value=0, max_value=1)})
df = df.assign(cluster=labels.values)
pick = st.selectbox("Inspect cluster", summary["cluster"].tolist(),
                    format_func=lambda c: f"#{c} — {summary.set_index('cluster').loc[c, 'top_terms']}")
sub = df[df["cluster"] == pick]
wk = sub.groupby(["week", "sentiment"]).size().reset_index(name="tickets")
wk["Sentiment"] = wk["sentiment"].map(ui.pretty)
ui.chart(ui.style(px.bar(wk, x="week", y="tickets", color="Sentiment", color_discrete_map=ui.sentiment_colors(),
                         category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER},
                         labels={"week": "Week", "tickets": "Tickets"},
                         title=f"Cluster #{pick}: weekly volume"),
                  y="Tickets"))
st.dataframe(ui.for_display(sub[["number", "opened_at", "short_description", "sentiment", "customer_comment"]]
                            .head(50)),
             width="stretch", hide_index=True,
             column_config={"Opened": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm")})
