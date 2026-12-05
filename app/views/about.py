import streamlit as st

import ui
from common import runtime
from sentiment_agent import __version__
from sentiment_agent.config import load_settings
from sentiment_agent.sentiment.engine import RULE_VERSION

ui.page_header("About", "Product documentation: what the application does, how it works and where its limits are.",
               badges=(f":gray-badge[Version {__version__}]", ":gray-badge[Proof of concept]"),
               display="Product|architecture")
settings = load_settings()
rules = settings.section("dissatisfaction")
model_cfg = settings.section("model")
rt = runtime()

with ui.card("overview", "Product overview", accent=True):
    st.markdown("**Sentiment Analysis Agent** analyses IT service-management tickets and customer feedback. It "
                "classifies sentiment as **positive, neutral, negative or highly unsatisfied**, tracks dissatisfaction, "
                "surfaces recurring issues and unusual weeks, and lets anyone score their own text. It was built as an "
                "HCLTech AI/ML internship project and is a research-oriented proof of concept.")

# ---------------------------------------------------------------- interactive architecture
# (zone, title, summary, details, modules). "local" never leaves the build machine; "public" is what the site serves.
STAGES = {
    "data": ("local", "Data", "Synthetic tickets · TWCS research sample",
             "1,000 synthetic ServiceNow-style tickets are generated deterministically; a 6,000-tweet random sample is "
             "drawn from TWCS. Raw TWCS, the sample and annotation files stay in the git-ignored data/ folder.",
             "tickets/generator.py · tickets/comments.py · twcs/prepare.py"),
    "sqlite": ("local", "SQLite", "Tickets, messages, runs, predictions, annotations",
               "One local database holds everything, with every model run recorded (model name, rule version).",
               "db/schema.sql · db/database.py · pipeline/ingest.py"),
    "engine": ("local", "Sentiment engine", "Pretrained RoBERTa + transparent rules",
               "RoBERTa scores negative / neutral / positive; negative texts with one decisive intensity cue, or at "
               f"least {rules.get('min_supporting_signals', 3)} supporting cues, become highly unsatisfied, with the "
               "reasons kept. "
               "VADER is the low-memory fallback.",
               "sentiment/engine.py · sentiment/backends.py · sentiment/dissatisfaction.py"),
    "analytics": ("local", "Analytics + evaluation", "Distribution, clusters, anomalies, human-label metrics",
                  "TF-IDF + hierarchical (average-linkage) groups, robust-z weekly anomalies, Wilson intervals; evaluation against human labels "
                  "with pilot exclusion, per-subset kappa and adjudication.",
                  "analytics/queries.py · analytics/insights.py · evaluation/evaluate.py"),
    "export": ("boundary", "Public export", "Synthetic demo DB + aggregate-only JSON",
               "export-public writes app_data/: the synthetic tickets with their predictions, aggregate TWCS statistics "
               "(small cells suppressed) and, only when complete, a pseudonymised evaluation summary. A file whitelist "
               "and tests block anything else.",
               "pipeline/export_public.py · tests/test_export_privacy.py"),
    "app": ("public", "Web app", "Streamlit · Intelligence Lab",
            "Nine pages read only app_data/. Live text analysis runs in memory and stores nothing. No external fonts, "
            "scripts or CDNs; the 3D core is ~12 KB of inline WebGL.",
            "app/streamlit_app.py · app/views/ · app/lab/ · app/assets/"),
}
ARCH = "about_stage"
st.session_state.setdefault(ARCH, "export")
with st.container(key="lab-panel-arch"):
    st.html('<div class="lab-label"><span><b>[ARCH]</b>System architecture</span>'
            '<span class="lab-meta">select a stage</span></div>')
    st.segmented_control("Stage", list(STAGES), key=ARCH, format_func=lambda k: STAGES[k][1].upper(),
                         label_visibility="collapsed", width="stretch")
    sel = st.session_state.get(ARCH) or "export"
    nodes = []
    for k, (zone, title, summary, *_rest) in STAGES.items():
        nodes.append(f'<div class="lab-node {zone}{" active" if k == sel else ""}"><i>{ui.esc(zone.upper())}</i>'
                     f'<b>{ui.esc(title)}</b><span>{ui.esc(summary)}</span></div>')
    st.html('<div class="lab-arch" role="img" aria-label="Data flows from local data through SQLite, the engine and '
            'analytics to the public export and the web app; only the export crosses the privacy boundary.">'
            '<div class="lab-zone-label local">LOCAL · RESEARCH MACHINE</div>'
            '<div class="lab-zone-label public">PUBLIC · HOSTED APP</div>'
            + '<span class="lab-arrow" aria-hidden="true">→</span>'.join(nodes) + "</div>")
    zone, title, summary, details, modules = STAGES[sel]
    ui.detail_list([("Stage", title), ("Zone", {"local": "Local only", "boundary": "Privacy boundary",
                                                  "public": "Public"}[zone]),
                    ("What it does", details), ("Code", modules)])

# ---------------------------------------------------------------- how it works + model
a, b = st.columns(2, gap="medium")
with ui.card("how", "How a text is classified", container=a):
    ui.steps([
        ("done", "1 · Model", "The pretrained model scores the text as negative, neutral or positive; the most likely "
                              "class is the model label."),
        ("done", "2 · Signals", "Only for negative texts: decisive cues (profanity, shouting, a threat to leave or "
                                "escalate, intense wording) and supporting cues (strong negativity, harsh words, "
                                "repeated contact, exclamations, mild profanity) are checked."),
        ("done", "3 · Rule", "One decisive cue, or at least "
                             f"{rules.get('min_supporting_signals', 3)} supporting cues together, makes the text highly "
                             "unsatisfied, and the cues that fired are recorded as the reason."),
    ])
with ui.card("model", "Model information", container=b):
    ui.detail_list([
        ("Model", model_cfg.get("name", "?")), ("Training", "Pretrained, used as-is (not fine-tuned)"),
        ("Classes", "Negative, neutral, positive"), ("Rule layer", RULE_VERSION),
        ("Strong negativity", f"p(negative) ≥ {rules.get('strong_negative_prob', 0.85)}"),
        ("Escalation threshold", f"1 decisive cue or ≥ {rules.get('min_supporting_signals', 3)} supporting cues"),
        ("Live analysis here", "RoBERTa" if rt.backend == "transformer" else "VADER lexicon baseline (low memory)"),
        ("Fallback", "VADER when the transformer cannot load or memory is below 1 GB"),
    ])

# ---------------------------------------------------------------- data sources
ui.section("Data sources")
data = [
    (ui.DATA_SOURCES["synthetic"][0], "Demonstration",
     "1,000 synthetic ServiceNow-style incident tickets generated deterministically for this proof of concept. They "
     "power the Monitor and Investigate pages and are never used to claim accuracy."),
    (ui.DATA_SOURCES["real"][0], "Research",
     "Customer Support on Twitter (Kaggle, DOI 10.34740/kaggle/dsv/8841, CC BY-NC-SA 4.0). A random sample of 6,000 "
     "messages was scored; only aggregate statistics are published."),
    (":gray-badge[:material/fact_check: Human labels]", "Evaluation",
     "A blinded, human-labelled subset of TWCS (in progress). The only data used to measure accuracy."),
]
for i, (col, (badge, title, body)) in enumerate(zip(st.columns(3, gap="medium"), data)):
    with ui.card(f"source-{i}", title, container=col):
        st.markdown(badge)
        st.markdown(body)

# ---------------------------------------------------------------- methodology, privacy, limitations
c, d = st.columns(2, gap="medium")
with ui.card("method", "Methodology", container=c):
    ui.insights([
        "Model outputs are **predictions**, never presented as ground truth.",
        "Accuracy is measured **only** against human labels on real tweets, separately for a representative random "
        "subset and an enriched subset.",
        "Research figures carry **95% Wilson intervals** for sampling error.",
        "Trend anomalies use a **robust z-score** (median and MAD) of weekly dissatisfied counts, threshold 2.",
        "Recurring issues are **TF-IDF + average-linkage** groups, cut where the grouping is most stable and "
        "deterministic: leads for investigation, not root causes.",
    ])
with ui.card("privacy", "Privacy", container=d):
    ui.insights([
        "Text entered in **Analyse text** is processed in memory and **not stored**.",
        "The hosted app ships **only aggregates** of real data: no tweet text, IDs or authors.",
        "**No third-party requests from the app's code**: no external fonts, scripts or analytics, and usage statistics are "
        "disabled in its config. The free hosting platform adds its own telemetry and analytics around the app.",
        "The theme preference is kept in your browser only.",
    ])
_agree = (rt.json_artifact("twcs_research_summary.json") or {}).get("vader_agreement") or {}
vader_line = ("The **VADER** fallback is much weaker than RoBERTa (13/18 vs 18/18 on test sentences)"
              + (f" and gives the same 3-class label as the stored RoBERTa predictions on only "
                 f"**{_agree['three_class']:.0%}** of {_agree['n']:,} real tweets (agreement, not accuracy)."
                 if _agree.get("n") else "."))
with ui.card("limits", "Known limitations"):
    ui.insights([
        "**Accuracy is not yet known**: the human annotation is pending.",
        "**Highly unsatisfied** over-triggers on recurrence wording (\"still\", \"again\", waiting times). The human "
        "evaluation decides whether the rule layer is kept, not hand-tuning.",
        vader_line,
        "Demo tickets are **synthetic**: their patterns were designed in. That includes the three incident waves, "
        "the higher dissatisfaction after SLA breaches, reopens and on high priority, and old tickets left open at "
        "random. Associations with those fields show that the pipeline recovers them, not facts about customers.",
        "**Customer sentiment needs a customer comment.** Tickets without one have no "
        "customer sentiment and are left out of every dissatisfaction share; their description's tone is shown "
        "separately as issue tone.",
        "Dissatisfaction signals escalate only texts the model rates negative. When the model says positive or "
        "neutral but at least 2 signals fire, the message is flagged **Needs review** instead; that flag is not "
        "yet validated against human labels.",
        "TWCS covers **Oct–Dec 2017** Twitter support conversations only.",
        "Ticket order uses **ITSM priority and SLA** (from the ticket); customer "
        "dissatisfaction is a separate sort and only breaks ties in the follow-up order.",
        "No per-visitor rate limiting; text analysis is processed one request at a time per server.",
    ])
st.caption(f"Version {__version__} · rules {RULE_VERSION} · runtime mode: {rt.mode}")
