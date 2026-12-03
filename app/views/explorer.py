import streamlit as st

import ui
from common import DEMO_BANNER, sentiment_badge, tickets
from sentiment_agent.analytics import queries as Q

st.title("Ticket explorer")
st.info(DEMO_BANNER, icon=":material/info:")
df = tickets()
c = st.columns(4)
q = c[0].text_input("Search text / number")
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
st.caption(f"{len(v):,} tickets")
st.dataframe(ui.for_display(v[["number", "opened_at", "category", "priority", "state", "short_description",
                               "sentiment", "confidence"]]),
             width="stretch", hide_index=True, height=320,
             column_config={"Opened": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
                            "Model confidence": st.column_config.NumberColumn(format="%.2f")})
if len(v):
    num = st.selectbox("Ticket detail", v["number"].tolist())
    t = v.set_index("number").loc[num]
    a, b = st.columns([3, 2])
    a.subheader(f"{num} · {t['short_description']}")
    a.write(t["description"])
    if isinstance(t["customer_comment"], str):
        a.markdown(f"**Customer comment** ({t['customer_comment_at']}):")
        a.markdown(f"> {t['customer_comment']}")
    b.markdown(f"**Sentiment:** {sentiment_badge(t['sentiment'])}  \n"
               f"**Model label:** {ui.pretty(t['model_label'])} (confidence {t['confidence']:.2f})  \n"
               f"**Signals:** {ui.signals_text(t['reasons']) or '—'}  \n"
               f"**Scored field:** {t['sentiment_field'].replace('_', ' ')}  \n"
               f"**Priority:** {t['priority']} · **State:** {t['state']}  \n"
               f"**Group:** {t['assignment_group']} · **Agent:** {t['assigned_to']}  \n"
               f"**SLA breached:** {'yes' if t['sla_breached'] else 'no'} · **Reopens:** {t['reopen_count']}")
