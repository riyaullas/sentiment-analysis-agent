import pandas as pd
import streamlit as st

import ui
from common import tickets
from sentiment_agent.analytics import queries as Q

ui.page_header("Ticket explorer", "Search, filter and open any demo ticket to investigate it in full.",
               source="synthetic", display="Case|investigation")
df = tickets()
FILTER_KEYS = ("ex_q", "ex_cat", "ex_sen", "ex_state", "ex_prio", "ex_team")


def _clear() -> None:
    for k in FILTER_KEYS:
        st.session_state[k] = "" if k == "ex_q" else []


with ui.card("filters"):
    q = st.text_input("Search", key="ex_q", placeholder="Ticket number, summary or customer comment",
                      help="Case-insensitive; matches the ticket number, the summary and the customer comment.",
                      icon=":material/search:")
    c = st.columns(5, vertical_alignment="bottom")
    cat = c[0].multiselect("Category", sorted(df["category"].unique()), key="ex_cat")
    sen = c[1].multiselect("Sentiment", Q.SENTIMENT_ORDER + [Q.NO_FEEDBACK], format_func=ui.pretty, key="ex_sen")
    state = c[2].multiselect("State", sorted(df["state"].dropna().unique()), key="ex_state")
    prio = c[3].multiselect("ITSM priority", sorted(df["priority"].dropna().unique()), key="ex_prio")
    team = c[4].multiselect("Team", sorted(df["assignment_group"].dropna().unique()), key="ex_team")

v = df
if q:
    ql = q.lower()
    v = v[v["number"].str.lower().str.contains(ql, regex=False) |
          v["short_description"].str.lower().str.contains(ql, regex=False) |
          v["customer_comment"].fillna("").str.lower().str.contains(ql, regex=False)]
for col, sel in (("category", cat), ("sentiment", sen), ("state", state), ("priority", prio),
                 ("assignment_group", team)):
    if sel:
        v = v[v[col].isin(sel)]
sort = st.session_state.setdefault("ex_sort", "Newest first")   # default keeps the earlier behaviour
v = Q.sort_tickets(v, sort).reset_index(drop=True)

active = sum(bool(x) for x in (q, cat, sen, state, prio, team))
bar = st.columns([4, 2, 1], vertical_alignment="center")
bar[0].markdown(f"**{len(v):,}** of {len(df):,} tickets" + (f" · :violet-badge[{active} filter{'s' if active > 1 else ''} active]"
                                                             if active else ""))
bar[1].selectbox("Sort by", list(Q.SORT_MODES), key="ex_sort", help=Q.SORT_HELP, label_visibility="collapsed")
bar[2].button("Clear filters", on_click=_clear, disabled=not active, icon=":material/filter_alt_off:",
              width="stretch")
if v.empty:
    ui.empty_state("explorer", "No tickets found", "Try a shorter search term or remove a filter.",
                   icon=":material/search_off:")
    st.stop()

table = pd.DataFrame({
    "Ticket": v["number"], "Opened": v["opened_at"], "Summary": v["short_description"], "Category": v["category"],
    "ITSM priority": v["priority"], "State": v["state"], "Sentiment": v["sentiment"].map(ui.pretty),
    "Confidence": v["confidence"].where(v["has_feedback"]),   # blank: no customer comment was scored
})
left, right = st.columns([3, 2], gap="medium")
with ui.card("results", "Tickets", f"{sort}. Select a row to open it.", container=left):
    event = st.dataframe(
        table, hide_index=True, width="stretch", height=560, on_select="rerun", selection_mode="single-row",
        key="explorer_table",
        column_order=["Ticket", "Summary", "Sentiment", "ITSM priority", "State", "Opened", "Category", "Confidence"],
        column_config={
            "Ticket": st.column_config.TextColumn(width=100, pinned=True),
            "Summary": st.column_config.TextColumn(width=230),
            "Sentiment": st.column_config.TextColumn(width=135),
            "ITSM priority": st.column_config.TextColumn(width=110, help="Service-desk priority (impact x urgency). Separate from customer sentiment."),
            "State": st.column_config.TextColumn(width=95),
            "Opened": st.column_config.DatetimeColumn(format="DD MMM YYYY", width=105),
            "Category": st.column_config.TextColumn(width=95),
            "Confidence": st.column_config.NumberColumn(format="%.2f", width=95,
                                                        help="Model's probability for its predicted class. Blank "
                                                             "when the ticket has no customer comment."),
        })
rows = event.selection.rows if event and event.selection else []
with right:
    if not rows:
        st.html('<div class="sa-hint">← Select a ticket. Showing the first ticket in the list.</div>')
    ui.ticket_detail(v.iloc[rows[0] if rows else 0], key="explorer", stacked=True)
