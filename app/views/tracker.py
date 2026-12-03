import pandas as pd
import streamlit as st

import ui
from common import tickets

ui.page_header("Dissatisfaction tracker",
               "Customers whose latest feedback is negative or highly unsatisfied, prioritised for follow-up.",
               source="synthetic", badges=(ui.PREDICTION_BADGE,))
with st.expander("How tickets are classified and prioritised", icon=":material/help:"):
    st.markdown(
        "The pretrained model outputs *positive / neutral / negative*. A ticket the model calls **negative** is "
        "escalated to **highly unsatisfied** when at least two transparent signals fire. Default priority: open "
        "tickets first, then most signals, then the model's probability of negative, then newest. "
        "The rule layer is a hypothesis under evaluation against human-labelled real data.")
    for name, help_text in ui.SIGNAL_HELP.items():
        st.markdown(f":gray-badge[{name}] {help_text}")

df = tickets()
SORTS = {
    "Priority (open first, most signals)": (["is_open", "dissatisfaction_score", "p_negative", "opened_at"],
                                            [False, False, False, False]),
    "Most signals": (["dissatisfaction_score", "p_negative", "opened_at"], [False, False, False]),
    "Newest first": (["opened_at"], [False]),
    "Oldest first": (["opened_at"], [True]),
}
with ui.card("filters"):
    c = st.columns([2, 2, 2, 2], vertical_alignment="bottom")
    cats = c[0].multiselect("Sentiment", ["highly_unsatisfied", "negative"], default=["highly_unsatisfied"],
                            format_func=ui.pretty)
    groups = c[1].multiselect("Assignment group", sorted(df["assignment_group"].dropna().unique()))
    prios = c[2].multiselect("Priority", sorted(df["priority"].dropna().unique()))
    sort = c[3].selectbox("Sort by", list(SORTS))
    only_open = st.toggle("Open tickets only", value=False)

view = df[df["sentiment"].isin(cats)]
if only_open:
    view = view[view["is_open"]]
if groups:
    view = view[view["assignment_group"].isin(groups)]
if prios:
    view = view[view["priority"].isin(prios)]
by, asc = SORTS[sort]
view = view.sort_values(by, ascending=asc).reset_index(drop=True)

open_view = view[view["is_open"]]
top_group = view["assignment_group"].value_counts()
oldest = open_view["opened_at"].min()
ui.kpi_row([
    {"label": "Tickets", "value": f"{len(view):,}", "context": "match the filters", "tone": "highly"},
    {"label": "Still open", "value": f"{len(open_view):,}", "context": f"{len(open_view) / max(1, len(view)):.0%} of these",
     "tone": "accent"},
    {"label": "Most affected team", "value": f"{top_group.iloc[0]:,}" if len(top_group) else "—",
     "context": top_group.index[0] if len(top_group) else "no tickets", "tone": "accent"},
    {"label": "Oldest open", "value": (f"{(df['opened_at'].max() - oldest).days} days" if pd.notna(oldest) else "—"),
     "context": oldest.strftime("opened %d %b %Y") if pd.notna(oldest) else "none open", "tone": "accent",
     "help": "Age relative to the newest ticket in the demo data."},
], key="tracker")

if view.empty:
    ui.empty_state("tracker", "No tickets match these filters",
                   "Try another sentiment, or clear the team and priority filters.", icon=":material/filter_alt_off:")
    st.stop()

table = pd.DataFrame({
    "Ticket": view["number"], "Opened": view["opened_at"], "Priority": view["priority"], "State": view["state"],
    "Team": view["assignment_group"], "Sentiment": view["sentiment"].map(ui.pretty),
    "Signals": view["dissatisfaction_score"].astype(int), "Customer comment": view["customer_comment"].fillna("—"),
})
with ui.card("table", f"{len(view):,} tickets",
             "Select a row to read the full ticket below. Long comments are shortened here; the detail shows them "
             "in full. Column headers sort the table."):
    event = st.dataframe(
        table, hide_index=True, width="stretch", height=min(420, 38 + 35 * len(table)),
        on_select="rerun", selection_mode="single-row", key="tracker_table",
        column_config={
            "Ticket": st.column_config.TextColumn(width=100, pinned=True),
            "Opened": st.column_config.DatetimeColumn(format="DD MMM YYYY", width=105),
            "Priority": st.column_config.TextColumn(width=110),
            "State": st.column_config.TextColumn(width=95),
            "Team": st.column_config.TextColumn(width=175),
            "Sentiment": st.column_config.TextColumn(width=135),
            "Signals": st.column_config.ProgressColumn(min_value=0, max_value=7, format="%d", width=95,
                                                       help="Number of dissatisfaction signals that fired (of 7)."),
            "Customer comment": st.column_config.TextColumn(width=520),
        })
    st.download_button("Download CSV", view.drop(columns=["week"], errors="ignore").to_csv(index=False).encode(),
                       "dissatisfied_tickets.csv", "text/csv", icon=":material/download:")

rows = event.selection.rows if event and event.selection else []
if rows:
    ui.ticket_detail(view.iloc[rows[0]], key="tracker")
else:
    st.html('<div class="sa-hint">↑ Select a ticket in the table. Showing the first ticket in the current order.</div>')
    ui.ticket_detail(view.iloc[0], key="tracker")
