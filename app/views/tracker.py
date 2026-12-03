import streamlit as st

import ui
from common import DEMO_BANNER, tickets

st.title("Dissatisfaction tracker")
st.info(DEMO_BANNER, icon=":material/info:")
df = tickets()
c = st.columns(3)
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
st.caption(f"{len(view):,} tickets — sorted by number of dissatisfaction signals, then negativity.")
cols = ["number", "opened_at", "priority", "state", "category", "assignment_group", "sentiment",
        "dissatisfaction_score", "reasons", "customer_comment"]
st.dataframe(ui.for_display(view[cols].rename(columns={"dissatisfaction_score": "signals"})),
             width="stretch", hide_index=True,
             column_config={"Customer comment": st.column_config.TextColumn(width="large"),
                            "Opened": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm")})
st.download_button("Download as CSV", view.to_csv(index=False).encode(), "dissatisfied_tickets.csv",
                   "text/csv", icon=":material/download:")
with st.expander("How is 'highly unsatisfied' decided?"):
    st.markdown(
        "The pretrained model outputs *positive / neutral / negative*. A ticket the model calls **negative** "
        "is escalated to **highly unsatisfied** when at least two transparent signals fire: very strong "
        "negativity (p ≥ 0.85), profanity, escalation/complaint language, repeated-contact language, urgency, "
        "shouting (caps) or repeated exclamation marks. The **Signals** column shows which signals fired. "
        "This rule layer is a hypothesis under evaluation against human-labelled real data.")
