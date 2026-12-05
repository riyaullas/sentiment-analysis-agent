"""Dissatisfaction tracker — operational monitor: an attention queue beside the filterable worklist and case file."""
import pandas as pd
import streamlit as st

import ui
from common import tickets

ui.page_header("Dissatisfaction tracker",
               "Customers whose latest feedback is negative or highly unsatisfied, prioritised for follow-up.",
               source="synthetic", badges=(ui.PREDICTION_BADGE,), display="Dissatisfaction|monitor")
with st.expander("How tickets are classified and prioritised", icon=":material/help:"):
    st.markdown(
        "The pretrained model outputs *positive / neutral / negative*. A ticket the model calls **negative** is "
        "escalated to **highly unsatisfied** when at least two transparent signals fire. Default priority: open "
        "tickets first, then most signals, then the model's probability of negative, then newest. "
        "The rule layer is a hypothesis under evaluation against human-labelled real data.")
    for name, help_text in ui.SIGNAL_HELP.items():
        st.markdown(f":gray-badge[{name}] {help_text}")

df = tickets()
newest = df["opened_at"].max()
PICK = "tracker_pick"
SORTS = {
    "Priority (open first, most signals)": (["is_open", "dissatisfaction_score", "p_negative", "opened_at"],
                                            [False, False, False, False]),
    "Most signals": (["dissatisfaction_score", "p_negative", "opened_at"], [False, False, False]),
    "Newest first": (["opened_at"], [False]),
    "Oldest first": (["opened_at"], [True]),
}


def _pick(number: str) -> None:
    st.session_state[PICK] = number


def _table_changed() -> None:
    st.session_state.pop(PICK, None)          # a table selection takes over from a queue pick


rail, work = st.columns([1, 3], gap="medium")

# ---------------------------------------------------------------- attention queue (real open + highly unsatisfied)
queue = df[df["is_open"] & (df["sentiment"] == "highly_unsatisfied")].sort_values(
    ["dissatisfaction_score", "p_negative", "opened_at"], ascending=[False, False, True])
with rail:
    with st.container(key="lab-panel-attn-queue"):
        st.html('<div class="lab-label"><span><b>[ATTN]</b>Queue</span>'
                f'<span class="lab-meta">{len(queue)} open</span></div>'
                '<p class="lab-note" style="margin-bottom:8px">Open tickets whose customer comment is highly '
                'unsatisfied, most signals first. Select one to open its case. Ages count from the newest demo '
                'ticket; the generator leaves some tickets open at random, so ages of months are a demo artefact.</p>')
        for _, t in queue.head(12).iterrows():
            age = (newest - t["opened_at"]).days
            st.button(f"{t['number']} · {age}d · {t['assignment_group']}", key=f"q-{t['number']}",
                      on_click=_pick, args=(t["number"],), width="stretch",
                      help=f"{t['short_description']} — {int(t['dissatisfaction_score'])} signals",
                      type="tertiary")
        if len(queue) > 12:
            st.html(f'<p class="lab-note">+ {len(queue) - 12} more in the worklist (filter: open only).</p>')

# ---------------------------------------------------------------- worklist
with work:
    with ui.card("filters"):
        c = st.columns([2, 2, 2, 2], vertical_alignment="bottom")
        cats = c[0].multiselect("Sentiment", ["highly_unsatisfied", "negative"], default=["highly_unsatisfied"],
                                format_func=ui.pretty)
        groups = c[1].multiselect("Assignment group", sorted(df["assignment_group"].dropna().unique()))
        prios = c[2].multiselect("Priority", sorted(df["priority"].dropna().unique()))
        sort = c[3].selectbox("Sort by", list(SORTS))
        t1, t2 = st.columns(2)
        only_open = t1.toggle("Open tickets only", value=False)
        n_review = int(df["needs_review"].sum())
        with_review = t2.toggle(f"Include comments flagged for review ({n_review})", value=False,
                                disabled=n_review == 0,
                                help="Comments the model did not rate negative although at least 2 dissatisfaction "
                                     "signals are present. Their label is unchanged; they need a person to read them. "
                                     + ("None in the demo data." if n_review == 0 else ""))

    view = df[df["sentiment"].isin(cats) | (with_review & df["needs_review"])]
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
        {"label": "Still open", "value": f"{len(open_view):,}",
         "context": f"{len(open_view) / max(1, len(view)):.0%} of these", "tone": "accent"},
        {"label": "Most affected team", "value": f"{top_group.iloc[0]:,}" if len(top_group) else "—",
         "context": top_group.index[0] if len(top_group) else "no tickets", "tone": "accent"},
        {"label": "Oldest open", "value": (f"{(newest - oldest).days} days" if pd.notna(oldest) else "—"),
         "context": oldest.strftime("opened %d %b %Y") if pd.notna(oldest) else "none open", "tone": "accent",
         "help": "Age relative to the newest ticket in the demo data. The synthetic generator leaves some tickets "
                 "open at random regardless of age, so very old open tickets are an artefact of the demo data, "
                 "not a realistic backlog."},
    ], key="tracker")

    if view.empty:
        ui.empty_state("tracker", "No tickets match these filters",
                       "Try another sentiment, or clear the team and priority filters.", icon=":material/filter_alt_off:")
        event = None
    else:
        table = pd.DataFrame({
            "Ticket": view["number"], "Opened": view["opened_at"], "Priority": view["priority"],
            "State": view["state"], "Team": view["assignment_group"], "Sentiment": view["sentiment"].map(ui.pretty) + view["needs_review"].map({True: " · needs review", False: ""}),
            "Signals": view["dissatisfaction_score"].astype(int),
            "Customer comment": view["customer_comment"].fillna("—"),
        })
        with ui.card("table", f"Worklist · {len(view):,} tickets",
                     "Select a row to open the case below. Long comments are shortened here; the case file shows "
                     "them in full. Column headers sort the table."):
            event = st.dataframe(
                table, hide_index=True, width="stretch", height=min(420, 38 + 35 * len(table)),
                on_select=_table_changed, selection_mode="single-row", key="tracker_table",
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
            st.download_button("Download CSV",
                               view.drop(columns=["week"], errors="ignore").to_csv(index=False).encode(),
                               "dissatisfied_tickets.csv", "text/csv", icon=":material/download:")

# ---------------------------------------------------------------- case file
rows = event.selection.rows if event is not None and event.selection else []
picked = st.session_state.get(PICK)
if rows:
    case = view.iloc[rows[0]]
elif picked and (df["number"] == picked).any():
    case = df[df["number"] == picked].iloc[0]
elif not view.empty:
    case = view.iloc[0]
    st.html('<div class="sa-hint">Select a queue entry or a worklist row. Showing the first worklist ticket.</div>')
else:
    case = None
if case is not None:
    st.html(f'<div class="lab-label" style="margin-top:12px"><span><b>[CASE]</b>{ui.esc(case["number"])}</span>'
            f'<span class="lab-meta">opened {(newest - case["opened_at"]).days} days before the newest ticket</span></div>')
    ui.ticket_detail(case, key="tracker")
