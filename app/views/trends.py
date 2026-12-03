import plotly.express as px
import streamlit as st

import ui
from common import tickets
from sentiment_agent.analytics import queries as Q

ui.page_header("Trends & anomalies", "Weekly sentiment, and weeks with unusually high dissatisfaction.",
               source="synthetic", badges=(ui.PREDICTION_BADGE,))
df = tickets()
pal = ui.palette()
weekly = Q.weekly_trend(df)
an = Q.anomalies(weekly)
peak = weekly.loc[weekly["dissatisfied_share"].idxmax()]
ui.kpi_row([
    {"label": "Weeks covered", "value": f"{len(weekly)}",
     "context": f"{weekly['week'].min():%d %b} – {weekly['week'].max():%d %b %Y}", "width": 220},
    {"label": "Anomalous weeks", "value": f"{len(an)}", "context": "robust z-score > 2",
     "help": "Weeks whose count of dissatisfied tickets is more than 2 robust standard deviations above the "
             "median (median absolute deviation)."},
    {"label": "Highest weekly share", "value": f"{peak['dissatisfied_share']:.0%}",
     "context": f"week of {peak['week']:%d %b}"},
])

ui.section("Dissatisfaction over time")
fig = px.line(weekly, x="week", y="dissatisfied_share", markers=True, title="Weekly dissatisfied share",
              labels={"week": "Week", "dissatisfied_share": "Dissatisfied"},
              color_discrete_sequence=[pal["accent"]])
if not an.empty:
    fig.add_scatter(x=an["week"], y=an["dissatisfied_share"], mode="markers", name="Anomalous week",
                    marker=dict(size=16, color="rgba(0,0,0,0)", symbol="circle",
                                line=dict(width=3, color=pal["accent"])))
fig.data[0].name = "Dissatisfied share"
fig.data[0].showlegend = True
ui.chart(ui.style(fig.update_layout(yaxis_tickformat=".0%"), y="Dissatisfied"))
if an.empty:
    st.success("No anomalous weeks detected (robust z > 2).", icon=":material/check_circle:")
else:
    st.dataframe(ui.for_display(an[["week", "total", "dissatisfied", "dissatisfied_share", "robust_z"]]),
                 hide_index=True, width="stretch",
                 column_config={"Week": st.column_config.DateColumn(format="YYYY-MM-DD"),
                                "Dissatisfied": st.column_config.NumberColumn(format="percent"),
                                "Robust z-score": st.column_config.NumberColumn(format="%.2f")})

ui.section("Volume")
long = weekly.melt(id_vars="week", value_vars=Q.SENTIMENT_ORDER, var_name="sentiment", value_name="tickets")
long["Sentiment"] = long["sentiment"].map(ui.pretty)
ui.chart(ui.style(px.area(long, x="week", y="tickets", color="Sentiment", color_discrete_map=ui.sentiment_colors(),
                          category_orders={"Sentiment": ui.SENTIMENT_LABEL_ORDER},
                          labels={"week": "Week", "tickets": "Tickets"},
                          title="Weekly ticket volume by sentiment"),
                  y="Tickets"))
heat = df.groupby(["week", "category"]).size().reset_index(name="tickets")
ui.chart(ui.style(px.density_heatmap(heat, x="week", y="category", z="tickets", histfunc="sum",
                                     color_continuous_scale=pal["sequential"],
                                     labels={"week": "Week", "category": "Category", "tickets": "Tickets"},
                                     title="Ticket volume by category and week")
                  .update_layout(coloraxis_colorbar_title_text="Tickets"),
                  legend=False))
