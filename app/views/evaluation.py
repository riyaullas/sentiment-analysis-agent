import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import runtime

st.title("Model evaluation (human-labelled real data)")
rt = runtime()
ev = rt.json_artifact("evaluation_latest.json")
st.markdown("Accuracy is measured **only** on real TWCS customer tweets labelled by humans. Synthetic "
            "demo tickets are never used to claim accuracy.")
if not ev:
    st.info("**Status: awaiting human labels.** A blinded annotation batch (300 random + 200 enriched "
            "tweets) has been prepared offline. Metrics will appear here once annotation is complete.",
            icon=":material/hourglass_empty:")
    st.stop()
ag = ev.get("agreement", {})
st.caption(f"Generated {ev['generated_at']}. Annotators: {', '.join(ag.get('annotators', []))}. "
           f"Gold items: {ag.get('gold_items')}.")
if ag.get("kappa_4cat") is not None:
    st.metric("Inter-annotator agreement (Cohen's κ, 4 categories)", f"{ag['kappa_4cat']:.2f}")
for subset, res in ev["results"].items():
    st.subheader(f"Subset: {subset}")
    st.caption(res.get("note", ""))
    c = st.columns(4)
    f4, f3 = res["four_category"], res["three_class_model_only"]
    c[0].metric("Accuracy (4 categories)", f"{f4['accuracy']:.1%}")
    c[1].metric("Macro-F1 (4 categories)", f"{f4['macro_f1']:.2f}")
    c[2].metric("Accuracy (3-class model only)", f"{f3['accuracy']:.1%}")
    c[3].metric("n", f4["n"])
    cm = pd.DataFrame(f4["confusion"], index=[f"Human: {ui.pretty(l)}" for l in f4["labels"]],
                      columns=[f"Model: {ui.pretty(l)}" for l in f4["labels"]])
    ui.chart(ui.style(px.imshow(cm, text_auto=True, color_continuous_scale=ui.palette()["sequential"],
                                title="Confusion matrix (4 categories)"),
                      legend=False))
