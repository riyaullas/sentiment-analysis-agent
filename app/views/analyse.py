import time

import streamlit as st

import ui
from common import demo_vader_agreement, engine, runtime, tickets
from lab.core3d import sentinel_core
from sentiment_agent.sentiment.dissatisfaction import needs_review, rule_signals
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
               badges=(model_badge, ":green-badge[:material/lock: Nothing you enter is stored]"),
               display="Analysis|console")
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


MIX = "analyse_last_mix"
console, core_col = st.columns([3, 2], gap="medium")
with console:
    with ui.card("input", "Customer feedback", "One message per line, up to 20 lines and "
                                               f"{rt.max_chars:,} characters per line."):
        st.html('<div class="sa-hint">Try an example:</div>')
        with st.container(horizontal=True, gap="small"):
            for name in [*EXAMPLES, "All four"]:
                st.button(name, key=f"ex_{name}", on_click=_use, args=(name,), type="tertiary",
                          icon=":material/playlist_add:" if name == "All four" else ":material/chat:")
        text = st.text_area("Text", key="analyse_text", height=200, max_chars=rt.max_chars * 20,
                            label_visibility="collapsed",
                            placeholder="e.g. This is the third time my VPN has failed this week - please escalate!")
        run = st.button("Analyse", type="primary", icon=":material/auto_awesome:")

with core_col:
    with st.container(key="lab-panel-1-analyse-core"):
        mix_label = st.empty()
        slot = st.empty()
        legend = st.empty()


def _show_core(shares: dict, state: str, key: str, label: str) -> None:
    mix_label.html(f'<div class="lab-label"><span><b>[CORE]</b>Sentinel core</span>'
                   f'<span class="lab-meta">{ui.esc(label)}</span></div>')
    with slot.container():
        sentinel_core(shares, state=state, height=330, key=key)
    legend.html('<div class="lab-legend">' + "".join(
        f'<div><i style="background:{ui.palette()["sentiment"][k]}"></i>{ui.pretty(k)}<b>{shares.get(k, 0):.0%}</b></div>'
        for k in ui.SENTIMENT_ORDER) + "</div>")


if st.session_state.get(MIX):
    idle_shares, idle_label = st.session_state[MIX], "ring = your last analysis"
else:
    demo = tickets().query("has_feedback")["sentiment"].value_counts(normalize=True)
    idle_shares, idle_label = {k: float(demo.get(k, 0)) for k in ui.SENTIMENT_ORDER}, "ring = demo ticket mix"

if not run:
    _show_core(idle_shares, "idle", "analyse_core", idle_label)
else:
    lines = [l.strip()[:rt.max_chars] for l in text.splitlines() if l.strip()][:20]
    if not lines:
        _show_core(idle_shares, "idle", "analyse_core", idle_label)
        st.warning("Please enter some text.", icon=":material/edit:")
        st.stop()
    # The core enters its analysis state while the engine actually runs. VADER scores in milliseconds, so the state
    # is held for at least 0.8 s to be perceptible; with RoBERTa the real scoring time dominates.
    _show_core(idle_shares, "analysing", "analyse_core_busy", f"analysing {len(lines)} message(s)…")
    t0 = time.perf_counter()
    eng = engine()
    res = eng.analyze(lines)
    elapsed = time.perf_counter() - t0
    time.sleep(max(0.0, 0.8 - elapsed))
    mix = {k: sum(r.category == k for r in res) / len(res) for k in ui.SENTIMENT_ORDER}
    st.session_state[MIX] = mix
    _show_core(mix, "idle", "analyse_core", f"ring = your {len(res)} message(s)")
    # VADER returns pseudo-probabilities (a fixed transform of its lexicon score), not calibrated probabilities.
    lexicon = "vader" in eng.model_name.lower()

    counts = {c: sum(r.category == c for r in res) for c in ui.SENTIMENT_ORDER}
    st.html('<div class="lab-readouts" style="margin:16px 0 6px 0">' + "".join(
        f'<div class="lab-readout{" alert" if c == "highly_unsatisfied" and counts[c] else ""}">'
        f'<div class="k">{ui.esc(ui.pretty(c))}</div><div class="v">{counts[c]}</div>'
        f'<div class="c">of {len(res)} message(s)</div></div>' for c in ui.SENTIMENT_ORDER) + "</div>")
    reviews = [needs_review(r.model_label, r.text, eng.min_signals) for r in res]
    n_review = sum(bool(x) for x in reviews)
    st.caption(f"Scored in {elapsed * 1000:.0f} ms with {eng.model_name}."
               + (f" {n_review} message(s) flagged **Needs review**: the model did not rate them negative, but the "
                  "text carries dissatisfaction signals." if n_review else ""))

    for row_start in range(0, len(res), 2):
        cols = st.columns(2, gap="medium")
        for col, (i, r), review in zip(cols, list(enumerate(res, start=1))[row_start:row_start + 2],
                                       reviews[row_start:row_start + 2]):
            with ui.card(f"result-{i}", container=col):
                head = st.columns([3, 2], vertical_alignment="center")
                head[0].markdown(f"**MESSAGE {i:02d}** · {ui.sentiment_badge(r.category)}"
                                 + (" :orange-badge[Needs review]" if review else ""))
                head[1].caption(f"lexicon score {r.confidence:.2f}" if lexicon else f"confidence {r.confidence:.2f}")
                st.text(r.text)   # visitor input is shown as plain text, never rendered as markdown/HTML
                st.caption("Lexicon scores (pseudo-probabilities, not calibrated)" if lexicon else "Model probabilities")
                ui.prob_bar(r.p_negative, r.p_neutral, r.p_positive)
                st.caption("Why this label")
                why = ([f"The VADER lexicon rates this text **{ui.pretty(r.model_label)}** (compound score rule, ±0.05)."]
                       if lexicon else
                       [f"The model's most likely class is **{ui.pretty(r.model_label)}** ({r.confidence:.2f})."])
                if review:
                    why.append(f"But **{len(review)}** dissatisfaction signals are present in the text. The rules "
                               "escalate only texts the model rates negative, so the label stays as it is; the "
                               "disagreement is flagged **Needs review** for a person to read.")
                elif r.model_label != "negative":
                    found = rule_signals(r.text)
                    why.append("No dissatisfaction signals in the text." if not found else
                               f"{len(found)} signal is present ({ui.signals_text(found)}); the rules escalate only "
                               f"texts the model rates negative, and {eng.min_signals} are needed to flag a review.")
                elif r.category == "highly_unsatisfied":
                    why.append(f"**{r.dissatisfaction_score}** intensity cue{'s' if r.dissatisfaction_score != 1 else ''}"
                               f" fired: one decisive cue (profanity, shouting, a threat to leave or escalate, intense "
                               f"wording) or at least {eng.min_supporting} supporting cues, so it was escalated to "
                               "**Highly unsatisfied**.")
                else:
                    why.append(f"**{r.dissatisfaction_score}** supporting cue{'s' if r.dissatisfaction_score != 1 else ''}"
                               f" and no decisive cue; escalation needs one decisive cue or {eng.min_supporting} "
                               "supporting cues, so it stays **Negative**.")
                if r.non_english:
                    why.append("This text looks **not English**. The model is English-only, so treat the label with "
                               "caution.")
                ui.insights(why)
                if r.reasons or review:
                    st.markdown(ui.signal_chips(r.reasons or review))
    st.caption(f"Analysed with {eng.model_name} · {RULE_VERSION}. Predictions are not human-verified.")
