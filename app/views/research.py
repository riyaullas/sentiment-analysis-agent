import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import runtime

ui.page_header("Real-data insights", "Model predictions on a random sample of real customer-support tweets (2017).",
               source="real", badges=(ui.PREDICTION_BADGE,))
rt = runtime()
s = rt.json_artifact("twcs_research_summary.json")
if not s:
    ui.empty_state("research", "Research summary not available", "This deployment does not include the aggregate TWCS "
                   "summary (`app_data/twcs_research_summary.json`).", icon=":material/cloud_off:")
    st.stop()
pal = ui.palette()
colors = ui.sentiment_colors()
dist = pd.DataFrame(s["distribution"]).set_index("category")
model = s.get("model") or {}
n_scored = s["sample"]["n_scored"]

ui.kpi_row([
    {"label": "Messages scored", "value": f"{n_scored:,}", "context": "simple random sample", "tone": "accent"},
    {"label": "Dissatisfied", "value": f"{dist.loc[['negative', 'highly_unsatisfied'], 'share'].sum():.0%}",
     "context": "negative + highly unsat.", "tone": "negative"},
    {"label": "Highly unsatisfied", "value": f"{dist.loc['highly_unsatisfied', 'share']:.0%}",
     "context": f"95% CI {dist.loc['highly_unsatisfied', 'ci95_low']:.1%} – {dist.loc['highly_unsatisfied', 'ci95_high']:.1%}",
     "tone": "highly"},
    {"label": "Brands", "value": f"{len(s['by_brand'])}", "context": "with at least 40 messages", "tone": "accent"},
], key="research")

# ---------------------------------------------------------------- methodology + disclosures
a, b = st.columns(2, gap="medium")
with ui.card("method", "Method", "How these numbers were produced.", container=a):
    ui.detail_list([
        ("Dataset", s.get("dataset", "TWCS")), ("Licence", s.get("licence", "CC BY-NC-SA 4.0")),
        ("Sample", s["sample"]["design"]), ("Messages", f"{n_scored:,} scored of {s['sample']['n_loaded']:,} sampled"),
        ("Model", model.get("model_name", "?")), ("Rules", model.get("rule_version", "?")),
        ("Scored", str(model.get("finished_at", "?"))),
        ("Intervals", "95% Wilson intervals for sampling error"),
    ])
with ui.card("limits", "Disclosures and limitations", "Read these before drawing conclusions.", container=b):
    ui.insights([
        "These are **model predictions, not human labels**. Accuracy is unknown until the human-labelled evaluation is "
        "complete (see Model evaluation).",
        "The sample covers **conversation-opening tweets from Oct–Dec 2017** with an identifiable brand. It does not "
        "describe all customer support, or support today.",
        "**Highly unsatisfied** is a rule layer under evaluation; it is known to over-trigger on recurrence wording "
        "such as 'again' or 'still'.",
        "Brand differences reflect **each brand's customers and topics**, not a measure of service quality.",
        "Intervals cover **sampling error only**, not model error. Hours are **UTC**; customers span many time zones.",
        "**No tweet text, IDs or authors** are published: only the aggregates in this page.",
    ])

# ---------------------------------------------------------------- distribution + daily
c1, c2 = st.columns([2, 3], gap="medium")
d = dist.reset_index()
d["Sentiment"] = d["category"].map(ui.pretty)
fig = px.bar(d, x="Sentiment", y="share", color="Sentiment", color_discrete_map=colors,
             category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER},
             error_y=d["ci95_high"] - d["share"], error_y_minus=d["share"] - d["ci95_low"],
             text=d["share"].map("{:.0%}".format), custom_data=["ci95_low", "ci95_high", "count"])
fig.update_traces(textposition="outside", cliponaxis=False, hovertemplate="%{x}: %{y:.1%} (95% CI %{customdata[0]:.1%}–"
                                                        "%{customdata[1]:.1%}, n=%{customdata[2]:,})<extra></extra>")
ui.chart_card("dist", "Predicted sentiment", "Share of the 6,000 sampled messages in each category, with 95% "
              "intervals for sampling error.", ui.style(fig, legend=False, height=320).update_yaxes(tickformat=".0%")
              .update_xaxes(tickvals=ui.SENTIMENT_LABEL_ORDER,
                            ticktext=["Positive", "Neutral", "Negative", "Highly<br>unsatisfied"]),
              container=c1)

daily = pd.DataFrame(s.get("daily") or [])
if not daily.empty:
    daily["day"] = pd.to_datetime(daily["day"])
    daily = daily[daily["n"] >= 30]
    fig = px.line(daily, x="day", y="dissatisfied", markers=True, color_discrete_sequence=[pal["accent"]],
                  custom_data=["n"], labels={"day": "Day", "dissatisfied": "Dissatisfied share"})
    fig.update_traces(hovertemplate="%{x|%d %b %Y}: %{y:.0%} (n=%{customdata[0]})<extra></extra>")
    ui.chart_card("daily", "Dissatisfied share per day",
                  "Days with at least 30 sampled messages only, so single days with few messages don't dominate.",
                  ui.style(fig, legend=False, height=320).update_yaxes(tickformat=".0%"), container=c2)

# ---------------------------------------------------------------- brands
br = pd.DataFrame(s["by_brand"])
with ui.card("brands", "Dissatisfied share by brand",
             "Predicted share of each brand's messages that are negative or highly unsatisfied (n = messages). "
             "Raise the minimum for steadier estimates."):
    n_min = st.slider("Minimum messages per brand", 40, 300, 80, step=20)
    sel = br[br["total"] >= n_min].sort_values("dissatisfied_share")
    fig = px.bar(sel, x="dissatisfied_share", y="brand", orientation="h", color_discrete_sequence=[pal["accent"]],
                 text=sel.apply(lambda r: f"{r['dissatisfied_share']:.0%} · n={int(r['total'])}", axis=1),
                 labels={"dissatisfied_share": "Dissatisfied share", "brand": ""})
    fig.update_traces(textposition="outside", cliponaxis=False,
                      hovertemplate="%{y}: %{x:.0%}<extra></extra>")
    st.caption(f"{len(sel)} brands shown")
    ui.chart(ui.style(fig, legend=False, height=max(320, 24 * len(sel))).update_xaxes(tickformat=".0%", range=[0, 1.1]))

# ---------------------------------------------------------------- signals + hour
e, f = st.columns(2, gap="medium")
sig = pd.Series(s["dissatisfaction_signal_counts"]).sort_values()
sig.index = [ui.SIGNAL_NAMES.get(i, i) for i in sig.index]
fig = px.bar(x=sig.values, y=sig.index, orientation="h", text=sig.values, color_discrete_sequence=[pal["accent"]],
             labels={"x": "Messages", "y": ""})
fig.update_traces(textposition="outside", cliponaxis=False)
ui.chart_card("signals", "Dissatisfaction signals fired",
              "How many negative messages triggered each signal (one message can trigger several).",
              ui.style(fig, legend=False, height=320), container=e)
hr = pd.Series(s["dissatisfied_share_by_hour_utc"]).rename(index=int).sort_index()
fig = px.line(x=hr.index, y=hr.values, markers=True, color_discrete_sequence=[pal["accent_2"]],
              labels={"x": "Hour (UTC)", "y": "Dissatisfied share"})
ui.chart_card("hours", "Dissatisfied share by hour (UTC)",
              "Hour the message was posted, in UTC. Not adjusted for customers' time zones.",
              ui.style(fig, x="Hour (UTC)", legend=False, height=320).update_yaxes(tickformat=".0%"), container=f)
