import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import tickets
from sentiment_agent.analytics import insights as I
from sentiment_agent.analytics import queries as Q

ui.page_header("Trends & anomalies", "How sentiment changes over time, and which weeks were unusual.",
               source="synthetic", badges=(ui.PREDICTION_BADGE,), display="Signal|timeline")
df = tickets()
pal = ui.palette()
colors = ui.sentiment_colors()

# Anomalies are always detected on the full period (the baseline must not move with the date filter).
weekly_all = Q.weekly_trend(df)
an_all = Q.anomalies(weekly_all)

lo, hi = df["opened_at"].min().date(), df["opened_at"].max().date()
PERIOD = "trend_period"
st.session_state.setdefault(PERIOD, (lo, hi))


def _on_brush() -> None:
    """Drag a box across the timeline to zoom the whole page to that period."""
    box = ((st.session_state.get("trend_share") or {}).get("selection", {}).get("box") or [None])[0]
    if box and box.get("x"):
        a, b = sorted(pd.to_datetime(box["x"][:2]).date)
        st.session_state[PERIOD] = (max(lo, a), min(hi, b))


def _reset() -> None:
    st.session_state[PERIOD] = (lo, hi)


with st.container(key="lab-panel-1-strip"):
    c1, c2, c3 = st.columns([3, 2, 1], vertical_alignment="bottom")
    rng = c1.date_input("Period", key=PERIOD, min_value=lo, max_value=hi, format="DD/MM/YYYY",
                        help="Or drag a box across the timeline below.")
    grain = c2.segmented_control("View", ["Weekly", "Monthly"], default="Weekly", width="stretch")
    c3.button("Full period", on_click=_reset, icon=":material/zoom_out_map:", width="stretch",
              disabled=tuple(st.session_state[PERIOD]) == (lo, hi))
start, end = (rng if isinstance(rng, tuple) and len(rng) == 2 else (lo, hi))
grain = grain or "Weekly"
view = df[(df["opened_at"].dt.date >= start) & (df["opened_at"].dt.date <= end)]
if view.empty:
    ui.empty_state("trends", "No tickets in this period", "Choose a wider date range.", icon=":material/event_busy:")
    st.stop()
if not view["has_feedback"].any():   # shares need tickets with a customer comment as their denominator
    ui.empty_state("trends-nofeedback", "No customer comments in this period",
                   f"{len(view):,} ticket(s) were opened, but none has a customer comment, so there is no customer "
                   "sentiment to chart. Choose a wider date range.", icon=":material/comments_disabled:")
    st.stop()

if grain == "Weekly":
    series = Q.weekly_trend(view).rename(columns={"week": "period"})
    period_label, fmt = "Week", "%d %b"
else:
    series = I.monthly_trend(view).rename(columns={"month": "period"})
    period_label, fmt = "Month", "%b %Y"
an = an_all[(an_all["week"].dt.date >= start) & (an_all["week"].dt.date <= end)]
peak = series.loc[series["dissatisfied_share"].idxmax()]

ui.kpi_row([
    {"label": f"{period_label}s shown", "value": f"{len(series)}", "context": f"{start:%d %b} – {end:%d %b %Y}",
     "tone": "accent"},
    {"label": "Tickets in period", "value": f"{len(view):,}",
     "context": f"{view['is_dissatisfied'].mean():.0%} of {int(view['has_feedback'].sum()):,} with feedback "
                f"dissatisfied", "tone": "accent"},
    {"label": "Anomalous weeks", "value": f"{len(an)}", "context": "robust z-score > 2", "tone": "negative",
     "help": "Weeks whose count of dissatisfied customer comments is more than 2 robust standard deviations above the median "
             "week of the whole period."},
    {"label": f"Highest {period_label.lower()}ly share", "value": f"{peak['dissatisfied_share']:.0%}",
     "context": f"{peak['period']:{fmt}}", "tone": "highly"},
], key="trends")

# ---------------------------------------------------------------- dissatisfied share over time
fig = px.line(series, x="period", y="dissatisfied_share", markers=True, color_discrete_sequence=[pal["accent"]],
              labels={"period": period_label, "dissatisfied_share": "Dissatisfied share"})
fig.data[0].name = "Dissatisfied share"
fig.data[0].showlegend = True
fig.update_traces(hovertemplate="%{x|%d %b %Y}: %{y:.0%}<extra></extra>")
if grain == "Weekly" and not an.empty:
    fig.add_scatter(x=an["week"], y=an["dissatisfied_share"], mode="markers", name="Anomalous week",
                    marker=dict(size=18, color="rgba(0,0,0,0)", line=dict(width=3, color=pal["sentiment"]["highly_unsatisfied"])),
                    hovertemplate="Anomalous week %{x|%d %b %Y}<extra></extra>")
overall = view["is_dissatisfied"].mean()
fig.add_hline(y=overall, line_dash="dot", line_color=pal["muted"],
              annotation_text=f"period average {overall:.0%}", annotation_position="top left")
ui.chart_card("share", f"Dissatisfied share per {period_label.lower()}",
              "Share of tickets with a customer comment whose comment is predicted negative or highly unsatisfied. "
              + ("Ringed points are anomalous weeks: unusually many dissatisfied tickets by count, so busy weeks can be "
                 "flagged without the highest share." if grain == "Weekly" else
                 "Anomalies are detected per week; switch to Weekly to see them."),
              ui.style(fig, y=None, height=360).update_yaxes(tickformat=".0%").update_layout(dragmode="select",
                                                                                     selectdirection="h"),
              on_select=_on_brush, chart_key="trend_share")
st.html('<div class="sa-hint">Drag across the timeline to zoom the page to those dates. "Full period" resets.</div>')

# ---------------------------------------------------------------- volume and mix
a, b = st.columns(2, gap="medium")
long = series.melt(id_vars="period", value_vars=Q.SENTIMENT_ORDER, var_name="sentiment", value_name="tickets")
long["Sentiment"] = long["sentiment"].map(ui.pretty)
fig = px.bar(long, x="period", y="tickets", color="Sentiment", color_discrete_map=colors,
             category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER}, labels={"period": period_label, "tickets": "Tickets"})
ui.chart_card("volume", f"Tickets with feedback per {period_label.lower()}",
              "Tickets with a customer comment, stacked by the comment's predicted sentiment. Tickets without a "
              "comment have no customer sentiment and are not shown.",
              ui.style(fig, y="Tickets", height=300).update_layout(barmode="stack", bargap=0.15), container=a)
long["share"] = long["tickets"] / long.groupby("period")["tickets"].transform("sum")
fig = px.area(long, x="period", y="share", color="Sentiment", color_discrete_map=colors,
              category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER}, labels={"period": period_label, "share": "Share"})
ui.chart_card("mix", "Sentiment mix over time", "Each point in time adds up to 100%, so changes in mix are "
              "visible even when volume changes.", ui.style(fig, y=None, height=300).update_yaxes(tickformat=".0%"),
              container=b)

# ---------------------------------------------------------------- anomaly explanations
ui.section("Unusual weeks", "What stood out in each anomalous week, compared with the whole period. Descriptive only. "
           "The demo data contains three designed incident waves, with more dissatisfied comments built in.")
if an.empty:
    st.success("No anomalous weeks in this period (robust z > 2).", icon=":material/check_circle:")
else:
    usual = df["subcategory"].value_counts(normalize=True)
    for col, (_, w) in zip(st.columns(min(3, len(an)), gap="medium"), an.sort_values("week").iterrows()):
        wk = df[df["week"] == w["week"]]
        top_sub = wk["subcategory"].value_counts(normalize=True)
        name, part = top_sub.index[0], top_sub.iloc[0]
        with ui.card(f"anomaly-{w['week']:%Y%m%d}", f"Week of {w['week']:%d %b %Y}",
                     f"Robust z-score {w['robust_z']:.1f}", container=col):
            ui.insights([f"**{int(w['dissatisfied'])}** of {int(w['total'])} tickets with feedback dissatisfied "
                         f"(**{w['dissatisfied_share']:.0%}**; all weeks together: "
                         f"{df['is_dissatisfied'].mean():.0%}).",
                         f"**{name}** made up **{part:.0%}** of that week's tickets (usually {usual.get(name, 0):.0%}).",
                         f"Volume was {int(w['all_tickets'])} tickets, against a median week of "
                         f"{int(weekly_all['all_tickets'].median())}."])

heat = view.groupby(["week", "category"]).size().reset_index(name="tickets")
fig = px.density_heatmap(heat, x="week", y="category", z="tickets", histfunc="sum",
                         color_continuous_scale=pal["sequential"],
                         labels={"week": "Week", "category": "", "tickets": "Tickets"})
ui.chart_card("heat", "Ticket volume by category and week",
              "Darker cells mean more tickets. Bursts in one row point to category-specific incidents.",
              ui.style(fig, legend=False, height=320).update_layout(coloraxis_colorbar_title_text="Tickets"))
