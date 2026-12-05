import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import ui
from common import runtime
from sentiment_agent.evaluation.metrics import wilson_ci

ui.page_header("Real-data insights", "Model predictions on a random sample of real customer-support tweets (2017).",
               display="Research|intelligence",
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

# ---------------------------------------------------------------- spec sheet | evidence
spec, evidence = st.columns([2, 5], gap="medium")
with spec:
    with st.container(key="lab-panel-spec"):
        st.html('<div class="lab-label"><span><b>[SPEC]</b>Method sheet</span></div>')
        ui.detail_list([
            ("Dataset", s.get("dataset", "TWCS")), ("Licence", s.get("licence", "CC BY-NC-SA 4.0")),
            ("Sample", s["sample"]["design"]), ("Messages", f"{n_scored:,} scored of {s['sample']['n_loaded']:,}"),
            ("Model", model.get("model_name", "?")), ("Rules", model.get("rule_version", "?")),
            ("Scored", str(model.get("finished_at", "?"))), ("Intervals", "95% Wilson, sampling error only"),
            ("Suppressed", f"cells under {(s.get('suppression') or {}).get('min_cell_n', 30)} messages"),
        ], stacked=True)
with evidence:
    d = dist.reset_index()
    d["Sentiment"] = d["category"].map(ui.pretty)
    fig = px.bar(d, x="Sentiment", y="share", color="Sentiment", color_discrete_map=colors,
                 category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER},
                 error_y=d["ci95_high"] - d["share"], error_y_minus=d["share"] - d["ci95_low"],
                 text=d["share"].map("{:.0%}".format), custom_data=["ci95_low", "ci95_high", "count"])
    fig.update_traces(textposition="outside", cliponaxis=False,
                      hovertemplate="%{x}: %{y:.1%} (95% CI %{customdata[0]:.1%}–%{customdata[1]:.1%}, "
                                    "n=%{customdata[2]:,})<extra></extra>")
    ui.chart_card("dist", "Predicted sentiment", "Share of the 6,000 sampled messages in each category, with 95% "
                  "intervals for sampling error.",
                  ui.style(fig, legend=False, height=300).update_yaxes(tickformat=".0%")
                  .update_xaxes(tickvals=ui.SENTIMENT_LABEL_ORDER,
                                ticktext=["Positive", "Neutral", "Negative", "Highly<br>unsatisfied"]))
    daily = pd.DataFrame(s.get("daily") or [])
    if not daily.empty:
        daily["day"] = pd.to_datetime(daily["day"])
        daily = daily[daily["n"] >= 30]
        fig = px.line(daily, x="day", y="dissatisfied", markers=True, color_discrete_sequence=[pal["accent"]],
                      custom_data=["n"], labels={"day": "Day", "dissatisfied": "Dissatisfied share"})
        fig.update_traces(hovertemplate="%{x|%d %b %Y}: %{y:.0%} (n=%{customdata[0]})<extra></extra>")
        ui.chart_card("daily", "Dissatisfied share per day",
                      "Days with at least 30 sampled messages only, so single days with few messages don't dominate.",
                      ui.style(fig, legend=False, height=260).update_yaxes(tickformat=".0%"))

with st.container(key="lab-panel-limits"):
    st.html('<div class="lab-label"><span><b>[READ FIRST]</b>Disclosures and limitations</span></div>')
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

# ---------------------------------------------------------------- brands: share with 95% Wilson intervals
br = pd.DataFrame(s["by_brand"])
br["dissatisfied"] = br["negative"] + br["highly_unsatisfied"]
ci = br.apply(lambda r: wilson_ci(int(r["dissatisfied"]), int(r["total"])), axis=1)
br["lo"], br["hi"] = [c[0] for c in ci], [c[1] for c in ci]
with ui.card("brands", "Brand ranking · dissatisfied share with 95% intervals",
             "Dots are each brand's predicted dissatisfied share; whiskers are 95% Wilson intervals computed from the "
             "published counts. Overlapping whiskers mean the ranking between those brands is not settled."):
    n_min = st.slider("Minimum messages per brand", 40, 300, 80, step=20)
    sel = br[br["total"] >= n_min].sort_values("dissatisfied_share")
    overall = float(dist.loc[["negative", "highly_unsatisfied"], "share"].sum())
    fig = go.Figure()
    fig.add_scatter(x=sel["dissatisfied_share"], y=sel["brand"], mode="markers",
                    marker=dict(size=9, color=[pal["signal"] if lo > overall else pal["accent"] for lo in sel["lo"]],
                                symbol="square"),
                    error_x=dict(type="data", symmetric=False, array=sel["hi"] - sel["dissatisfied_share"],
                                 arrayminus=sel["dissatisfied_share"] - sel["lo"], color=pal["muted"], thickness=1.5,
                                 width=0),
                    customdata=sel[["total", "lo", "hi"]].values.tolist(),
                    hovertemplate="%{y}: %{x:.0%} (95% CI %{customdata[1]:.0%}–%{customdata[2]:.0%}, "
                                  "n=%{customdata[0]})<extra></extra>")
    fig.add_vline(x=overall, line_dash="dot", line_color=pal["muted"],
                  annotation_text=f"all messages {overall:.0%}", annotation_position="bottom right")
    st.caption(f"{len(sel)} brands shown. Orange: the whole interval lies above the overall share.")
    ui.chart(ui.style(fig, legend=False, height=max(320, 24 * len(sel)), x="Dissatisfied share")
             .update_xaxes(tickformat=".0%", range=[0, 1]).update_yaxes(showgrid=False))

# ---------------------------------------------------------------- signals + hour
e, f, g = st.columns(3, gap="medium")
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

agree = s.get("vader_agreement") or {}
if agree.get("matrix_reference_rows"):
    m = pd.DataFrame(agree["matrix_reference_rows"]).T.reindex(index=ui.SENTIMENT_ORDER, columns=ui.SENTIMENT_ORDER)
    short = ["Pos", "Neu", "Neg", "HU"]
    fig = go.Figure(go.Heatmap(z=m.values, x=short, y=short, text=m.values, texttemplate="%{text}",
                               colorscale=[[0, ui.palette()["sequential"][0]], [1, pal["signal"]]], showscale=False,
                               xgap=2, ygap=2,
                               hovertemplate="RoBERTa %{y} → VADER %{x}: %{z} messages<extra></extra>"))
    ui.chart_card("agreement", "Model agreement matrix",
                  f"Rows: stored RoBERTa result; columns: live VADER result, on the same {agree['n']:,} tweets. "
                  f"Same 3-class label on {agree['three_class']:.0%}. Agreement between models, not accuracy.",
                  ui.style(fig, legend=False, height=300, x="VADER (live)", y="RoBERTa (stored)")
                  .update_yaxes(autorange="reversed", showgrid=False), container=g)
