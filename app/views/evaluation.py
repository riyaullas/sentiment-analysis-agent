import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import runtime

ui.page_header("Model evaluation", "Accuracy is measured only against human labels on real customer tweets.",
               source="real", badges=(":gray-badge[:material/block: Synthetic tickets never used for accuracy]",))
rt = runtime()
ev = rt.json_artifact("evaluation_latest.json")
if not ev:
    with ui.card("pending", "Evaluation pending: awaiting human labels",
                 "No accuracy figures are shown until real tweets have been labelled by people."):
        ui.steps([("done", "Annotation batch prepared", "300 random + 200 enriched tweets, blinded"),
                  ("current", "Human annotation", "At least 2 annotators, following the annotation guidelines"),
                  ("todo", "Agreement check", "Cohen's κ between annotators"),
                  ("todo", "Metrics published", "Accuracy, macro-F1 and confusion matrix")])
    st.caption("What will be reported: accuracy and macro-F1 for the 4 categories and for the model's own 3 classes, "
               "separately for the representative random subset and the enriched subset.")
    st.stop()
ag = ev.get("agreement", {})
st.caption(f"Generated {ev['generated_at']}. Annotators: {', '.join(ag.get('annotators', []))}. "
           f"Gold items: {ag.get('gold_items')}.")
if ag.get("kappa_4cat") is not None:
    ui.kpi_row([{"label": "Annotator agreement (κ)", "value": f"{ag['kappa_4cat']:.2f}",
                 "context": "Cohen's κ, 4 categories", "width": 240}])
for subset, res in ev["results"].items():
    ui.section(f"Subset: {subset}", res.get("note"))
    f4, f3 = res["four_category"], res["three_class_model_only"]
    ui.kpi_row([
        {"label": "Accuracy (4 categories)", "value": f"{f4['accuracy']:.1%}", "width": 220},
        {"label": "Macro-F1 (4 categories)", "value": f"{f4['macro_f1']:.2f}", "width": 220},
        {"label": "Accuracy (3-class model)", "value": f"{f3['accuracy']:.1%}", "width": 220},
        {"label": "Items", "value": f"{f4['n']:,}"},
    ])
    cm = pd.DataFrame(f4["confusion"], index=[f"Human: {ui.pretty(l)}" for l in f4["labels"]],
                      columns=[f"Model: {ui.pretty(l)}" for l in f4["labels"]])
    ui.chart(ui.style(px.imshow(cm, text_auto=True, color_continuous_scale=ui.palette()["sequential"],
                                title="Confusion matrix (4 categories)"),
                      legend=False))
