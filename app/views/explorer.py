import pandas as pd
import streamlit as st

import ui
from common import tickets
from sentiment_agent.analytics import queries as Q

ui.page_header("Ticket explorer", "Search the demo tickets and open one to see its full detail.",
               source="synthetic")
df = tickets()
with st.container(border=True):
    c = st.columns([2, 1, 1, 1])
    q = c[0].text_input("Search", placeholder="Ticket number, summary or customer comment",
                        help="Searches the ticket number, the summary and the customer comment.")
    cat = c[1].multiselect("Category", sorted(df["category"].unique()))
    sen = c[2].multiselect("Sentiment", Q.SENTIMENT_ORDER, format_func=ui.pretty)
    state = c[3].multiselect("State", sorted(df["state"].dropna().unique()))
v = df
if q:
    ql = q.lower()
    v = v[v["number"].str.lower().str.contains(ql, regex=False) |
          v["short_description"].str.lower().str.contains(ql, regex=False) |
          v["customer_comment"].fillna("").str.lower().str.contains(ql, regex=False)]
for col, sel in (("category", cat), ("sentiment", sen), ("state", state)):
    if sel:
        v = v[v[col].isin(sel)]
active = sum(bool(x) for x in (q, cat, sen, state))
st.caption(f"{len(v):,} of {len(df):,} tickets" + (f" · {active} filter{'s' if active > 1 else ''} active"
                                                     if active else ""))
if v.empty:
    ui.empty_state("explorer", "No tickets found", "Try a shorter search term or remove a filter.", icon=":material/search_off:")
    st.stop()

st.dataframe(ui.for_display(v[["number", "opened_at", "category", "priority", "state", "short_description",
                               "sentiment", "confidence"]]),
             width="stretch", hide_index=True, height=320,
             column_config={"Opened": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
                            "Model confidence": st.column_config.NumberColumn(format="%.2f")})

ui.section("Ticket detail")
num = st.selectbox("Ticket", v["number"].tolist())
t = v.set_index("number").loc[num]
with st.container(border=True):
    a, b = st.columns([3, 2], gap="large")
    with a:
        st.markdown(f"#### {num} · {t['short_description']}")
        st.markdown(f"{ui.sentiment_badge(t['sentiment'])} :gray-badge[{t['priority']}] :gray-badge[{t['state']}]")
        st.write(t["description"])
        if isinstance(t["customer_comment"], str):
            when = pd.to_datetime(t["customer_comment_at"])
            st.markdown(f"**Customer comment** · {when:%d %b %Y, %H:%M}" if pd.notna(when) else "**Customer comment**")
            st.markdown(f"> {t['customer_comment']}")
    with b:
        st.markdown("**Model**")
        st.markdown(f"{ui.pretty(t['model_label'])} · confidence {t['confidence']:.2f}  \n"
                    f"Scored field: {t['sentiment_field'].replace('_', ' ')}")
        st.markdown("**Signals**")
        st.markdown(ui.signal_chips(t["reasons"]))
        st.markdown("**Handling**")
        st.markdown(f"Group: {t['assignment_group']}  \nAgent: {t['assigned_to']}  \n"
                    f"SLA: {'breached' if t['sla_breached'] else 'met'} · Reopens: {t['reopen_count']}")
