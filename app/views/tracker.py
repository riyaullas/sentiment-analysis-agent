import pandas as pd
import streamlit as st

import ui
from common import tickets

ui.page_header("Dissatisfaction tracker", "Tickets with negative or highly unsatisfied feedback, most signals first.",
               source="synthetic", badges=(ui.PREDICTION_BADGE,))
with st.expander("How is 'highly unsatisfied' decided?", icon=":material/help:"):
    st.markdown(
        "The pretrained model outputs *positive / neutral / negative*. A ticket the model calls **negative** "
        "is escalated to **highly unsatisfied** when at least two transparent signals fire: very strong "
        "negativity (p ≥ 0.85), profanity, escalation/complaint language, repeated-contact language, urgency, "
        "shouting (caps) or repeated exclamation marks. The **Signals** column shows which signals fired. "
        "This rule layer is a hypothesis under evaluation against human-labelled real data.")

df = tickets()
with st.container(border=True):
    c = st.columns([2, 1, 2], vertical_alignment="bottom")
    cats = c[0].multiselect("Sentiment", ["highly_unsatisfied", "negative"], default=["highly_unsatisfied"],
                            format_func=ui.pretty)
    only_open = c[1].toggle("Open tickets only", value=False)
    groups = c[2].multiselect("Assignment group", sorted(df["assignment_group"].dropna().unique()))
view = df[df["sentiment"].isin(cats)]
if only_open:
    view = view[view["is_open"]]
if groups:
    view = view[view["assignment_group"].isin(groups)]
view = view.sort_values(["dissatisfaction_score", "p_negative", "opened_at"], ascending=[False, False, False])

open_view = view[view["is_open"]]
top_group = view["assignment_group"].value_counts()
oldest = open_view["opened_at"].min()
ui.kpi_row([
    {"label": "Tickets", "value": f"{len(view):,}", "context": "match the filters"},
    {"label": "Still open", "value": f"{len(open_view):,}",
     "context": f"{len(open_view) / max(1, len(view)):.0%} of these"},
    {"label": "Most affected group", "value": f"{top_group.iloc[0]:,}" if len(top_group) else "—",
     "context": top_group.index[0] if len(top_group) else "no tickets", "width": 240},
    {"label": "Oldest open", "value": (f"{(df['opened_at'].max() - oldest).days} days" if pd.notna(oldest) else "—"),
     "context": oldest.strftime("opened %d %b %Y") if pd.notna(oldest) else "none open",
     "help": "Age relative to the newest ticket in the demo data."},
])

if view.empty:
    ui.empty_state("tracker", "No tickets match these filters", "Try another sentiment, or clear the assignment-group filter.",
                   icon=":material/filter_alt_off:")
else:
    st.caption(f"{len(view):,} tickets, sorted by number of dissatisfaction signals, then negativity.")
    cols = ["number", "opened_at", "priority", "state", "category", "assignment_group", "sentiment",
            "dissatisfaction_score", "reasons", "customer_comment"]
    st.dataframe(ui.for_display(view[cols].rename(columns={"dissatisfaction_score": "signals"})),
                 width="stretch", hide_index=True,
                 column_config={"Customer comment": st.column_config.TextColumn(width="large"),
                                "Opened": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm")})
    st.download_button("Download as CSV", view.to_csv(index=False).encode(), "dissatisfied_tickets.csv",
                       "text/csv", icon=":material/download:")
