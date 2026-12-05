"""Dissatisfaction tracker — operational monitor: an attention queue beside the filterable worklist and case file."""
import pandas as pd
import streamlit as st

import ui
from common import tickets
from sentiment_agent.analytics import queries as Q

ui.page_header("Dissatisfaction tracker",
               "Customers whose latest feedback is negative or highly unsatisfied, prioritised for follow-up.",
               source="synthetic", badges=(ui.PREDICTION_BADGE,), display="Dissatisfaction|monitor")
with st.expander("How tickets are classified and prioritised", icon=":material/help:"):
    st.markdown(
        "The pretrained model outputs *positive / neutral / negative*. A ticket the model calls **negative** is "
        "escalated to **highly unsatisfied** when at least two transparent signals fire. "
        "The rule layer is a hypothesis under evaluation against human-labelled real data.\n\n"
        "**Two different kinds of urgency.** *ITSM priority* (P1 Critical to P5 Planning) comes from impact x "
        "urgency set by the service desk, and the *SLA* is the resolution target that follows from it. "
        "*Customer dissatisfaction* (sentiment and signals) is the model's reading of the customer's words. "
        "**Follow-up order** (the default) puts open tickets first, then ITSM priority, then SLA breached, then "
        "longest past its SLA; dissatisfaction only breaks remaining ties. Choose *Customer dissatisfaction* to "
        "sort by the customer's words instead.")
    for name, help_text in ui.SIGNAL_HELP.items():
        st.markdown(f":gray-badge[{name}] {help_text}")

df = tickets()
newest = df["opened_at"].max()
PICK = "tracker_pick"


def _sla_text(hours: float) -> str:
    """'3 d over' / '5 h left' from hours past the SLA (negative = time left)."""
    if pd.isna(hours):
        return "—"
    h = abs(hours)
    amount = f"{h / 24:.0f} d" if h >= 48 else f"{h:.0f} h"
    return f"{amount} {'over' if hours > 0 else 'left'}"


def _pick(number: str) -> None:
    st.session_state[PICK] = number


def _table_changed() -> None:
    st.session_state.pop(PICK, None)          # a table selection takes over from a queue pick


rail, work = st.columns([1, 3], gap="medium")

# ---------------------------------------------------------------- attention queue (real open + highly unsatisfied)
queue = Q.sort_tickets(df[df["is_open"] & (df["sentiment"] == "highly_unsatisfied")], "Follow-up order")
with rail:
    with st.container(key="lab-panel-attn-queue"):
        st.html('<div class="lab-label"><span><b>[ATTN]</b>Queue</span>'
                f'<span class="lab-meta">{len(queue)} open</span></div>'
                '<p class="lab-note" style="margin-bottom:8px">Open tickets whose customer comment is highly '
                'unsatisfied, in follow-up order (ITSM priority, then SLA). Select one to open its case. Ages count from the newest demo '
                'ticket; the generator leaves some tickets open at random, so ages of months are a demo artefact.</p>')
        for _, t in queue.head(12).iterrows():
            age = (newest - t["opened_at"]).days
            st.button(f"{t['number']} · P{int(t['priority_rank'])} · {age}d · {t['assignment_group']}",
                      key=f"q-{t['number']}",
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
        prios = c[2].multiselect("ITSM priority", sorted(df["priority"].dropna().unique()))
        sort = c[3].selectbox("Sort by", list(Q.SORT_MODES), help=Q.SORT_HELP)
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
    view = Q.sort_tickets(view, sort).reset_index(drop=True)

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
            "Ticket": view["number"], "Opened": view["opened_at"], "ITSM priority": view["priority"],
            "SLA": [("Breached · " if b else "Within · ") + _sla_text(h) for b, h in
                    zip(view["sla_breached"].astype(bool), view["sla_over_hours"])],
            "State": view["state"], "Team": view["assignment_group"], "Sentiment": view["sentiment"].map(ui.pretty) + view["needs_review"].map({True: " · needs review", False: ""}),
            "Dissatisfaction signals": view["dissatisfaction_score"].astype(int),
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
                    "ITSM priority": st.column_config.TextColumn(width=110, help="Service-desk priority from impact "
                                                                 "x urgency. Not derived from sentiment."),
                    "SLA": st.column_config.TextColumn(width=150, help="Resolution target from the ITSM priority. "
                                                       "Over/left is measured at resolution, or for open tickets at "
                                                       "the newest timestamp in the demo data."),
                    "State": st.column_config.TextColumn(width=95),
                    "Team": st.column_config.TextColumn(width=175),
                    "Sentiment": st.column_config.TextColumn(width=135),
                    "Dissatisfaction signals": st.column_config.ProgressColumn(
                        min_value=0, max_value=7, format="%d", width=95,
                        help="Signals in the customer's comment that fired (of 7). From sentiment, not ITSM priority."),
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
