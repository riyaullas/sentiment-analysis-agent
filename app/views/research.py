import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import runtime

ui.page_header("Real-data insights", "Model predictions on a random sample of real customer-support tweets.",
               source="real", badges=(ui.PREDICTION_BADGE,))
rt = runtime()
s = rt.json_artifact("twcs_research_summary.json")
if not s:
    ui.empty_state("research", "Research summary not available", "This deployment does not include the aggregate TWCS "
                   "summary (`app_data/twcs_research_summary.json`).", icon=":material/cloud_off:")
    st.stop()
accent = ui.palette()["accent"]
dist = pd.DataFrame(s["distribution"]).set_index("category")
model_name = (s.get("model") or {}).get("model_name", "?")
ui.kpi_row([
    {"label": "Messages scored", "value": f"{s['sample']['n_scored']:,}", "context": "random sample", "width": 210},
    {"label": "Dissatisfied", "value": f"{dist.loc[['negative', 'highly_unsatisfied'], 'share'].sum():.0%}",
     "context": "negative + highly unsat.", "help": "Predicted share; see the chart for 95% intervals."},
    {"label": "Highly unsatisfied", "value": f"{dist.loc['highly_unsatisfied', 'share']:.0%}",
     "context": f"95% CI {dist.loc['highly_unsatisfied', 'ci95_low']:.0%}–"
                f"{dist.loc['highly_unsatisfied', 'ci95_high']:.0%}"},
    {"label": "Brands", "value": f"{len(s['by_brand'])}", "context": "with resolved brand"},
])
with st.expander("About this sample", icon=":material/help:"):
    st.markdown(f"**Design:** {s['sample']['design']}.  \n**Model:** `{model_name}`.  \n"
                "Intervals are 95% Wilson intervals for sampling error only; they say nothing about model error, "
                "which will be measured on the human-labelled subset (see *Model evaluation*).")

ui.section("Sentiment")
d = dist.reset_index()
d["Sentiment"] = d["category"].map(ui.pretty)
fig = px.bar(d, x="Sentiment", y="share", color="Sentiment", color_discrete_map=ui.sentiment_colors(),
             category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER},
             error_y=d["ci95_high"] - d["share"], error_y_minus=d["share"] - d["ci95_low"],
             labels={"share": "Share of messages"},
             title="Predicted sentiment distribution (95% Wilson CI for sampling error)")
ui.chart(ui.style(fig.update_layout(yaxis_tickformat=".0%"), y="Share of messages", legend=False))

ui.section("Brands", "Only brands with enough messages are shown; raise the minimum for steadier estimates.")
br = pd.DataFrame(s["by_brand"])
n_min = st.slider("Minimum messages per brand", 40, 300, 80, step=20)
br = br[br["total"] >= n_min].sort_values("dissatisfied_share")
ui.chart(ui.style(px.bar(br, x="dissatisfied_share", y="brand", orientation="h", text="total",
                         labels={"dissatisfied_share": "Dissatisfied", "brand": "Brand", "total": "Messages"},
                         color_discrete_sequence=[accent],
                         title=f"Predicted dissatisfied share by brand ({len(br)} brands, n on bars)")
                  .update_layout(xaxis_tickformat=".0%"),
                  x="Dissatisfied", legend=False, height=max(400, 22 * len(br))))

ui.section("Signals and timing")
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
