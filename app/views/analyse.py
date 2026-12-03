import streamlit as st

import ui
from common import engine, runtime

rt = runtime()
model_badge = (":blue-badge[:material/memory: Model: RoBERTa (pretrained)]" if rt.backend == "transformer"
               else ":gray-badge[:material/memory: Model: VADER lexicon baseline]")
ui.page_header("Analyse text", "Score your own feedback with the same model and rules the dashboard uses.",
               badges=(model_badge, ":green-badge[:material/lock: Nothing you enter is stored]"))
if rt.backend_note:
    st.info(rt.backend_note, icon=":material/info:")
text = st.text_area("Text", height=160, max_chars=rt.max_chars * 20,
                    placeholder="e.g. This is the third time my VPN has failed this week - please escalate!",
                    help="One item per line, up to 20 lines.")
if st.button("Analyse", type="primary", icon=":material/auto_awesome:"):
    lines = [l.strip()[:rt.max_chars] for l in text.splitlines() if l.strip()][:20]
    if not lines:
        st.warning("Please enter some text.", icon=":material/edit:")
        st.stop()
    with st.spinner("Analysing…"):
        eng = engine()
        res = eng.analyze(lines)
    counts = {}
    for r in res:
        counts[r.category] = counts.get(r.category, 0) + 1
    if len(res) > 1:
        st.markdown("**Summary** · " + " ".join(f"{ui.sentiment_badge(c)} {counts[c]}"
                                                for c in ui.SENTIMENT_ORDER if c in counts))
    for r in res:
        with st.container(border=True):
            st.markdown(ui.sentiment_badge(r.category))
            st.text(r.text)   # visitor input is shown as plain text, never rendered as markdown/HTML
            c = st.columns(4)
            c[0].metric("Negative probability", f"{r.p_negative:.2f}")
            c[1].metric("Neutral probability", f"{r.p_neutral:.2f}")
            c[2].metric("Positive probability", f"{r.p_positive:.2f}")
            c[3].metric("Dissatisfaction signals", r.dissatisfaction_score)
            if r.reasons:
                st.markdown(ui.signal_chips(r.reasons))
    st.caption(f"Model: {eng.model_name}. Predictions are not human-verified.")
