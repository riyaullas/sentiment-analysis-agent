import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import runtime

st.title("Research: real customer tweets (TWCS)")
rt = runtime()
s = rt.json_artifact("twcs_research_summary.json")
st.warning("Results below are **model predictions** on a random sample of real customer tweets from the "
           "Customer Support on Twitter dataset (2017). They are **not** human-verified labels. "
           "No tweet text is published here (CC BY-NC-SA 4.0 dataset; aggregates only).", icon=":material/warning:")
if not s:
    st.error("Research summary not available in this deployment.")
    st.stop()
accent = ui.palette()["accent"]
st.caption(f"Sample: {s['sample']['design']}; n = {s['sample']['n_scored']:,}. Model: "
           f"{(s.get('model') or {}).get('model_name', '?')}.")
dist = pd.DataFrame(s["distribution"])
dist["Sentiment"] = dist["category"].map(ui.pretty)
fig = px.bar(dist, x="Sentiment", y="share", color="Sentiment", color_discrete_map=ui.sentiment_colors(),
             category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER},
             error_y=dist["ci95_high"] - dist["share"], error_y_minus=dist["share"] - dist["ci95_low"],
             labels={"share": "Share of messages"},
             title="Predicted sentiment distribution (95% Wilson CI for sampling error)")
ui.chart(ui.style(fig.update_layout(yaxis_tickformat=".0%"), y="Share of messages", legend=False))

br = pd.DataFrame(s["by_brand"])
n_min = st.slider("Minimum messages per brand", 40, 300, 80, step=20)
br = br[br["total"] >= n_min].sort_values("dissatisfied_share")
ui.chart(ui.style(px.bar(br, x="dissatisfied_share", y="brand", orientation="h", text="total",
                         labels={"dissatisfied_share": "Dissatisfied", "brand": "Brand", "total": "Messages"},
                         color_discrete_sequence=[accent],
                         title="Predicted dissatisfied share by brand (n on bars)")
                  .update_layout(xaxis_tickformat=".0%"),
                  x="Dissatisfied", legend=False, height=max(400, 22 * len(br))))

a, b = st.columns(2)
sig = pd.Series(s["dissatisfaction_signal_counts"]).sort_values()
sig.index = [ui.SIGNAL_NAMES.get(i, i) for i in sig.index]
ui.chart(ui.style(px.bar(x=sig.values, y=sig.index, orientation="h", title="Dissatisfaction signals fired",
                         labels={"x": "Messages", "y": "Signal"}, color_discrete_sequence=[accent]),
                  x="Messages", legend=False), a)
hr = pd.Series(s["dissatisfied_share_by_hour_utc"]).rename(index=int).sort_index()
ui.chart(ui.style(px.line(x=hr.index, y=hr.values, markers=True, title="Dissatisfied share by hour (UTC)",
                          labels={"x": "Hour (UTC)", "y": "Dissatisfied"}, color_discrete_sequence=[accent])
                  .update_layout(yaxis_tickformat=".0%"),
                  x="Hour (UTC)", legend=False), b)
