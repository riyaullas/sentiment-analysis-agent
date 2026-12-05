import pandas as pd
import plotly.express as px
import streamlit as st

import ui
from common import runtime

ui.page_header("Model evaluation", "How well the model and rules agree with people, measured only on real tweets.",
               source="real", badges=(":gray-badge[:material/block: Synthetic tickets never used for accuracy]",),
               display="Validation|protocol")
rt = runtime()
ev = rt.json_artifact("evaluation_latest.json")          # published only when annotation is COMPLETE
prog = rt.json_artifact("annotation_status.json") or {}   # counts only: no items, labels or text

# Batch composition (from the annotation status file; the fallback is twcs_batch_20261130, verified against its key).
BATCH = {"random": 300, "enriched": 200, "pilot_random": 32, "pilot_enriched": 18, **{
    k: v for k, v in (prog.get("composition") or {}).items() if k in ("random", "enriched", "pilot_random",
                                                                     "pilot_enriched")}}
annotators = prog.get("annotators") or {}
STAGE_TEXT = {"awaiting_annotation": "awaiting human labels", "annotation_in_progress": "annotation in progress",
              "ready_for_evaluation": "annotation complete, evaluation not yet published",
              "needs_attention": "annotation files need attention", "batch_prepared": "annotation sheets not issued"}
stage = "evaluation complete" if ev else STAGE_TEXT.get(prog.get("stage"), "awaiting human labels")
labelled_any = any((a.get("labelled") or 0) > 0 for a in annotators.values())
done_all = bool(annotators) and all(a.get("state") == "complete" for a in annotators.values())
status, comp = st.columns([2, 3], gap="medium")
with status:
    with ui.card("pending", f"Status · {stage}",
                 "No accuracy or agreement figures are shown until both annotators have labelled every item." if not ev
                 else "Metrics below come from the latest complete evaluation report.", accent=True):
        progress_note = (" · ".join(f"{a} {r.get('labelled', 0)}/{r.get('expected', '?')}"
                                    for a, r in annotators.items()) or "2 annotators, pilot first, then independent")
        ui.steps([("done", "Annotation batch prepared", "500 tweets, blinded, item codes instead of tweet IDs"),
                  ("done" if ev or done_all else "current", "Human annotation", progress_note),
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

# ---------------------------------------------------------------- annotation progress (counts only)
ui.section("Annotation progress", "Counts of labelled tweets per annotator, from the local annotation files. "
           "Label distributions are not shown while annotation is open, so neither annotator can be influenced.")
cards = []
for a, r in annotators.items():
    cards.append({"label": f"Annotator {a}", "value": f"{r.get('labelled', 0)} / {r.get('expected', '?')}",
                  "context": f"pilot {r.get('pilot_labelled', 0)}/{r.get('pilot_expected', '?')} · "
                             f"main {r.get('main_labelled', 0)}/{r.get('main_expected', '?')}",
                  "tone": "accent" if r.get("state") == "complete" else "neutral",
                  "help": "Pilot items are labelled first and discussed; the main round is labelled independently."})
cards.append({"label": "Evaluation set", "value": f"{r_eval + e_eval}",
              "context": f"{r_eval} random + {e_eval} enriched, after the pilot", "tone": "neutral",
              "help": "Items that count once both annotators have labelled them. Items both mark unclear, and "
                      "unresolved disagreements, are left out of the gold set."})
cards.append({"label": "Annotator agreement", "value": (f"κ {ev['agreement']['kappa_4cat']:.2f}"
                                                         if ev and ev.get("agreement", {}).get("kappa_4cat") is not None
                                                         else "Pending"),
              "context": "Cohen's κ, 4 categories" if ev else "needs both annotators to finish", "tone": "neutral"})
ui.kpi_row(cards, key="progress")
if not annotators:
    st.caption("Annotation status not published yet.")
elif labelled_any and not ev:
    st.caption("Partial labels never produce published figures: agreement and accuracy are computed only once "
               "every non-pilot item has two labels.")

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

c_map, c_lim = st.columns(2, gap="medium")
with ui.card("mapping", "How predictions are compared", "The label mapping is fixed before any result exists.",
             container=c_map):
    ui.insights([
        "**4 categories (model + rules):** the system's stored category is compared with the human label. The "
        "definitions are the same on both sides, so nothing is relabelled.",
        "**3 classes (model only):** the model's own positive / neutral / negative label is compared with the human "
        "label, with highly unsatisfied counted as negative. The model cannot output the 4th category, so this "
        "separates the model from the rule layer.",
        "Tweets labelled **unclear** are left out. **Model outputs are never used as reference labels**, and "
        "nothing is tuned on these tweets.",
    ])
with ui.card("limits", "Limitations and threats to validity", container=c_lim):
    ui.insights([
        "**One source:** Twitter customer-support messages from Oct–Dec 2017, mostly from large consumer brands. "
        "Results may not carry over to ITSM tickets, which this app also shows (synthetic, never evaluated).",
        "**Two annotators** with written guidelines. Their agreement limits how precise any accuracy can be.",
        "**Highly unsatisfied** is a judgement about escalation; if annotators disagree on it, the 3-class result "
        "is the primary one.",
        "The rules were re-scored once after the batch was drawn (v1 → v1.1, a bug fix made before any labels "
        "existed); none of the 500 batch items changed category.",
        "With 268 random tweets, the 95% interval for accuracy is at most about ±6 percentage points wide.",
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
        {"label": "Macro-F1 · 4 categories", "value": f"{f4['macro_f1']:.2f}",
         "context": (f"precision {f4['macro_precision']:.2f} · recall {f4['macro_recall']:.2f}"
                     if "macro_precision" in f4 else "model + rules"), "tone": "accent"},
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

# ---------------------------------------------------------------- annotator agreement detail
aa = ag.get("annotator_agreement")
if aa:
    ui.section("Where the annotators disagree", "Computed on the main round (pilot excluded), before any comparison "
               "with the model.")
    d1, d2 = st.columns(2, gap="medium")
    cm = pd.DataFrame(aa["confusion"], index=[ui.pretty(l) for l in aa["labels"]],
                      columns=[ui.pretty(l) for l in aa["labels"]])
    fig = px.imshow(cm, text_auto=True, color_continuous_scale=ui.palette()["sequential"],
                    labels={"x": f"Annotator {aa['columns']}", "y": f"Annotator {aa['rows']}", "color": "Items"})
    ui.chart_card("ann-cm", f"Annotator {aa['rows']} vs annotator {aa['columns']}",
                  "Each cell counts tweets by the label each annotator chose. The diagonal is agreement.",
                  ui.style(fig, x=f"Annotator {aa['columns']}", y=f"Annotator {aa['rows']}", legend=False,
                           height=340), container=d1)
    pcat = pd.DataFrame([{"Label": ui.pretty(k), "Agreement": v["specific_agreement"], "Both": v["both"],
                          f"{aa['rows']} used": v["count_a"], f"{aa['columns']} used": v["count_b"]}
                         for k, v in aa["per_category"].items()])
    with ui.card("ann-cat", "Agreement per category",
                 "Specific agreement: when one annotator used a label, how often the other used it too.",
                 container=d2):
        st.dataframe(pcat, hide_index=True, width="stretch",
                     column_config={"Agreement": st.column_config.NumberColumn(format="%.2f")})
        pairs = aa.get("disagreement_pairs") or []
        if pairs:
            ui.insights([f"**{ui.pretty(p['pair'][0])} vs {ui.pretty(p['pair'][1])}**: {p['count']} tweet(s)"
                         for p in pairs[:3]])
