import streamlit as st

import ui
from common import engine, runtime, sentiment_badge

st.title("Analyse text")
rt = runtime()
st.write("Paste customer feedback or a ticket update. One item per line (max 20 lines). "
         "Nothing you enter is stored.")
if rt.backend_note:
    st.info(rt.backend_note)
text = st.text_area("Text", height=160, max_chars=rt.max_chars * 20,
                    placeholder="e.g. This is the third time my VPN has failed this week - please escalate!")
if st.button("Analyse", type="primary"):
    lines = [l.strip()[:rt.max_chars] for l in text.splitlines() if l.strip()][:20]
    if not lines:
        st.warning("Please enter some text.")
        st.stop()
    eng = engine()
    res = eng.analyze(lines)
    for r in res:
        with st.container(border=True):
            st.markdown(sentiment_badge(r.category))
            st.text(r.text)   # visitor input is shown as plain text, never rendered as markdown/HTML
            c = st.columns(4)
            c[0].metric("Negative probability", f"{r.p_negative:.2f}")
            c[1].metric("Neutral probability", f"{r.p_neutral:.2f}")
            c[2].metric("Positive probability", f"{r.p_positive:.2f}")
            c[3].metric("Dissatisfaction signals", r.dissatisfaction_score)
            if r.reasons:
                st.caption("Signals: " + ui.signals_text(r.reasons))
    st.caption(f"Model: {eng.model_name}. Predictions are not human-verified.")
