import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import runtime

ui.page_header("Model evaluation", "How well the model and rules agree with people, measured only on real tweets.",
               source="real", badges=(":gray-badge[:material/block: Synthetic tickets never used for accuracy]",),
               display="Validation|protocol")
rt = runtime()
ev = rt.json_artifact("evaluation_latest.json")

# Composition of the annotation batch twcs_batch_20261130 (verified against the batch key; docs/annotation_guidelines.md).
BATCH = {"random": 300, "enriched": 200, "pilot_random": 32, "pilot_enriched": 18}
status, comp = st.columns([2, 3], gap="medium")
with status:
    with ui.card("pending", "Status · awaiting human labels" if not ev else "Status · evaluation complete",
                 "No accuracy figures are shown until real tweets have been labelled by people." if not ev else
                 "Metrics below come from the latest complete evaluation report.", accent=True):
        ui.steps([("done", "Annotation batch prepared", "500 tweets, blinded, item codes instead of tweet IDs"),
                  ("done" if ev else "current", "Human annotation", "2 annotators, pilot first, then independent"),
                  ("done" if ev else "todo", "Agreement check", "Cohen's κ per subset, bootstrap 95% interval"),
                  ("done" if ev else "todo", "Metrics published", "Accuracy, macro-F1, per-class F1, confusion matrix")])
with comp:
    with st.container(key="lab-panel-batch"):
        st.html('<div class="lab-label"><span><b>[BATCH]</b>What gets measured</span>'
                '<span class="lab-meta">twcs_batch_20261130 · 500 tweets</span></div>')
        r_eval = BATCH["random"] - BATCH["pilot_random"]
        e_eval = BATCH["enriched"] - BATCH["pilot_enriched"]
        pilot = BATCH["pilot_random"] + BATCH["pilot_enriched"]
        segs = [("rep", "Random · representative", r_eval), ("diag", "Enriched · diagnostic", e_eval),
                ("pilot", "Pilot · excluded", pilot)]
        st.html('<div class="lab-batch" role="img" aria-label="Batch composition: '
                + ", ".join(f"{n} {lbl}" for _, lbl, n in segs) + '">'
                + "".join(f'<span class="{c}" style="flex:{n}"><b>{n}</b>{ui.esc(lbl)}</span>' for c, lbl, n in segs)
                + "</div>")
        ui.insights([
            f"**{r_eval} random** tweets estimate real-world performance. The pilot rows happened to include "
            f"{BATCH['pilot_random']} random tweets, and the rest remain a simple random sample.",
            f"**{e_eval} enriched** tweets oversample rare and ambiguous cases. They are for error analysis only and "
            "are never pooled with the random subset.",
            f"**{pilot} pilot** tweets are discussed between annotators first, so they are excluded from agreement "
            "and accuracy and reported separately.",
        ])

# ---------------------------------------------------------------- method (always shown)
a, b = st.columns([3, 2], gap="medium")
with ui.card("method", "Annotation method", "From the project's annotation guidelines (v1).", container=a):
    ui.insights([
        "**500 real customer tweets** in batch twcs_batch_20261130: **300 random** (representative) and "
        "**200 enriched** (oversampled rare and ambiguous cases, not representative).",
        "Each annotator labels **independently and blind**: the model's prediction is hidden.",
        "Labels: positive, neutral, negative, highly unsatisfied, or unclear (excluded). Highly unsatisfied means "
        "\"a support lead would want this escalated today because of the customer's emotional state\".",
        "A **pilot of 50 items** is compared and discussed first; then the rest is labelled independently.",
        "**Agreement** is measured with Cohen's κ. The gold set is the items where annotators agree.",
        "If agreement on highly unsatisfied vs negative is low, the **3-class result is primary** and the 4th "
        "category is reported as exploratory.",
    ])
with ui.card("plan", "What will be reported", "Separately for the random and the enriched subsets.", container=b):
    ui.insights([
        "**Accuracy** with a 95% interval, and **macro-F1**, for the 4 categories (model + rules).",
        "The same for the **model's own 3 classes**, which isolates the effect of the rule layer.",
        "**Per-class** precision, recall and F1, and a **confusion matrix**.",
        "Only the random subset estimates real-world performance; the enriched subset is for error analysis.",
    ])


if not ev:
    st.stop()

# ---------------------------------------------------------------- results (only when real labels exist)
ag = ev.get("agreement", {})
st.caption(f"Generated {ev.get('generated_at', '?')}. Annotators: {', '.join(ag.get('annotators', [])) or '?'}. "
           f"Gold items: {ag.get('gold_items', '?')}.")
agreement = [{"label": "Gold items", "value": f"{ag.get('gold_items', 0):,}", "context": "annotators agree",
              "tone": "accent"}]
for key, label in (("kappa_4cat", "Agreement κ (4 categories)"), ("kappa_3class", "Agreement κ (3 classes)")):
    if ag.get(key) is not None:
        agreement.append({"label": label, "value": f"{ag[key]:.2f}", "context": "Cohen's κ", "tone": "accent"})
ui.kpi_row(agreement, key="agreement")

for subset, res in ev.get("results", {}).items():
    f4, f3 = res["four_category"], res["three_class_model_only"]
    ui.section(f"Subset: {subset}", res.get("note"))
    lo, hi = f4.get("accuracy_ci95", (None, None))
    ui.kpi_row([
        {"label": "Accuracy · 4 categories", "value": f"{f4['accuracy']:.1%}",
         "context": f"95% CI {lo:.1%} – {hi:.1%}" if lo is not None else "model + rules", "tone": "accent"},
        {"label": "Macro-F1 · 4 categories", "value": f"{f4['macro_f1']:.2f}", "context": "model + rules",
         "tone": "accent"},
        {"label": "Accuracy · 3 classes", "value": f"{f3['accuracy']:.1%}", "context": "model only", "tone": "neutral"},
        {"label": "Items", "value": f"{f4['n']:,}", "context": "gold labels", "tone": "neutral"},
    ], key=f"res-{subset}")
    c1, c2 = st.columns(2, gap="medium")
    pc = pd.DataFrame(f4["per_class"]).T.reset_index().rename(columns={"index": "label"})
    pc["Label"] = pc["label"].map(ui.pretty)
    with ui.card(f"perclass-{subset}", "Per-class results (4 categories)", "Precision, recall and F1 per label.",
                 container=c1):
        st.dataframe(pc[["Label", "precision", "recall", "f1", "support"]], hide_index=True, width="stretch",
                     column_config={"precision": st.column_config.NumberColumn("Precision", format="%.2f"),
                                    "recall": st.column_config.NumberColumn("Recall", format="%.2f"),
                                    "f1": st.column_config.NumberColumn("F1", format="%.2f"),
                                    "support": st.column_config.NumberColumn("Items")})
    cm = pd.DataFrame(f4["confusion"], index=[ui.pretty(l) for l in f4["labels"]],
                      columns=[ui.pretty(l) for l in f4["labels"]])
    fig = px.imshow(cm, text_auto=True, color_continuous_scale=ui.palette()["sequential"],
                    labels={"x": "Model + rules", "y": "Human gold label", "color": "Items"})
    ui.chart_card(f"cm-{subset}", "Confusion matrix", "Rows are human labels, columns are predictions. The diagonal "
                  "is agreement.", ui.style(fig, x="Model + rules", y="Human gold label", legend=False, height=340),
                  container=c2)
