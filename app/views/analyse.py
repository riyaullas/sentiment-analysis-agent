import streamlit as st

import ui
from common import demo_vader_agreement, engine, runtime
from sentiment_agent.sentiment.engine import RULE_VERSION

rt = runtime()
model_badge = (":blue-badge[:material/memory: Model: RoBERTa (pretrained)]" if rt.backend == "transformer"
               else ":gray-badge[:material/memory: Model: VADER lexicon baseline]")
live_is_roberta = rt.backend == "transformer"
ui.page_header("Analyse text",
               "Score customer feedback with the same model and rules as the dashboard's stored predictions."
               if live_is_roberta else
               "Score customer feedback with the VADER lexicon baseline and the dashboard's rules. The dashboard's "
               "stored predictions come from RoBERTa, so results here can differ from them.",
               badges=(model_badge, ":green-badge[:material/lock: Nothing you enter is stored]"))
if rt.backend_note:
    st.info(rt.backend_note, icon=":material/info:")
if not live_is_roberta:
    demo = demo_vader_agreement()
    real = ((rt.json_artifact("twcs_research_summary.json") or {}).get("vader_agreement") or {})
    parts = [f"{demo['three_class']:.0%} of {demo['n']:,} demo ticket comments"]
    if real.get("n"):
        parts.append(f"{real['three_class']:.0%} of {real['n']:,} real customer tweets")
    st.caption("VADER is a low-memory fallback and is weaker than RoBERTa (13 of 18 test sentences correct, against "
               f"18 of 18). It gives the same positive / neutral / negative label as the stored RoBERTa predictions "
               f"on {' and '.join(parts)}. That is agreement between two models, not accuracy.")

# Fictional examples written for this demo. Their names describe the wording, not a verified label.
EXAMPLES = {
    "Praise": "Thanks Priya, the VPN has been stable all day since the update. Great job!",
    "Question": "Could you tell me when the replacement laptop will be ready to collect?",
    "Complaint": "Outlook still isn't syncing after the fix. It is slowing my work down.",
    "Escalation": "This is the THIRD time I'm raising this. SAP has been down for 2 days and nobody responds. "
                  "Escalate to your manager now!!!",
}


def _use(name: str) -> None:
    st.session_state["analyse_text"] = ("\n".join(EXAMPLES.values()) if name == "All four" else EXAMPLES[name])


with ui.card("input", "Customer feedback", "One message per line, up to 20 lines and "
                                           f"{rt.max_chars:,} characters per line."):
    st.html('<div class="sa-hint">Try an example:</div>')
    with st.container(horizontal=True, gap="small"):
        for name in [*EXAMPLES, "All four"]:
            st.button(name, key=f"ex_{name}", on_click=_use, args=(name,), type="tertiary",
                      icon=":material/playlist_add:" if name == "All four" else ":material/chat:")
    text = st.text_area("Text", key="analyse_text", height=180, max_chars=rt.max_chars * 20,
                        label_visibility="collapsed",
                        placeholder="e.g. This is the third time my VPN has failed this week - please escalate!")
    run = st.button("Analyse", type="primary", icon=":material/auto_awesome:")

if run:
    lines = [l.strip()[:rt.max_chars] for l in text.splitlines() if l.strip()][:20]
    if not lines:
        st.warning("Please enter some text.", icon=":material/edit:")
        st.stop()
    with st.spinner("Analysing…"):
        eng = engine()
        res = eng.analyze(lines)
    # VADER returns pseudo-probabilities (a fixed transform of its lexicon score), not calibrated probabilities.
    lexicon = "vader" in eng.model_name.lower()

    if len(res) > 1:
        counts = {c: sum(r.category == c for r in res) for c in ui.SENTIMENT_ORDER}
        with ui.card("summary", f"Summary of {len(res)} messages"):
            st.markdown("  ".join(f"{ui.sentiment_badge(c)} **{n}**" for c, n in counts.items() if n))

    for i, r in enumerate(res, start=1):
        with ui.card(f"result-{i}"):
            head = st.columns([3, 1], vertical_alignment="center")
            head[0].markdown(f"**Message {i}** · {ui.sentiment_badge(r.category)}")
            head[1].caption(f"lexicon score {r.confidence:.2f}" if lexicon else f"confidence {r.confidence:.2f}")
            st.text(r.text)   # visitor input is shown as plain text, never rendered as markdown/HTML
            st.caption("Lexicon scores (pseudo-probabilities, not calibrated)" if lexicon else "Model probabilities")
            ui.prob_bar(r.p_negative, r.p_neutral, r.p_positive)
            st.caption("Why this label")
            why = ([f"The VADER lexicon rates this text **{ui.pretty(r.model_label)}** (compound score rule, ±0.05)."]
                   if lexicon else
                   [f"The model's most likely class is **{ui.pretty(r.model_label)}** ({r.confidence:.2f})."])
            if r.model_label != "negative":
                why.append("Dissatisfaction signals are only checked when the model predicts negative.")
            elif r.category == "highly_unsatisfied":
                why.append(f"**{r.dissatisfaction_score}** signals fired (at least {eng.min_signals} needed), so it "
                           "was escalated to **Highly unsatisfied**.")
            else:
                why.append(f"**{r.dissatisfaction_score}** signal{'s' if r.dissatisfaction_score != 1 else ''} fired; "
                           f"{eng.min_signals} are needed to escalate, so it stays **Negative**.")
            ui.insights(why)
            if r.reasons:
                st.markdown(ui.signal_chips(r.reasons))
    st.caption(f"Analysed with {eng.model_name} · {RULE_VERSION}. Predictions are not human-verified.")
