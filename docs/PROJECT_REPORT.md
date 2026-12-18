# Project Report: Sentiment Analysis Agent

**Status: 2026-12-05.** Production runs `main` at `e9ddf64`, with rules `dissatisfaction-rules-v1.2`, at <https://sentimentanalysisagent.streamlit.app>. The production check is recorded at `6e7b5f7`. **Human evaluation has not started:** 0/500 labels for A1 and 0/500 for A2. So **no human-validated accuracy exists yet**, and none is claimed here.

> **How to read the figures in this report**
> - **Synthetic tickets** are generated demonstration data. Their patterns were designed in, so they are never used for accuracy claims.
> - **TWCS** is real customer-support data. The figures given for it are **model predictions**, not ground truth.
> - **AI-reference figures** (§6 and §7) compare the system with labels assigned by **Claude**, an AI model. They are **agreement with an AI labeller**, not accuracy against people.
> - **Human-validated accuracy** will come only from the two-annotator evaluation (§8), which is still pending.

## 1. Problem statement

- IT service desks receive large volumes of tickets and customer comments.
- Leads need to see **how customers feel**, **who is very dissatisfied right now** and **which issues keep recurring**.
- Reading everything by hand doesn't scale, and plain three-way sentiment doesn't separate an ordinary complaint from a customer who should be escalated today.

**Mentor brief** (HCLTech AI/ML internship):
- generate ITSM tickets, about 1,000;
- analyse them with AI, including sentiment;
- chart the results (highly unsatisfied, negative, positive…);
- use SQLite for the proof of concept;
- present a Streamlit (or Power BI/Tableau) dashboard;
- explore Kaggle data and trends.

**Goal of this project:** a working, publicly hosted proof of concept that:
- classifies text into **positive, neutral, negative and highly unsatisfied**, with a reason for every escalation;
- tracks dissatisfaction, recurring issues and trends on an ITSM-style ticket set;
- applies the same model to real customer-support data;
- comes with an honest, reproducible evaluation design.

## 2. Architecture and technology stack

```
TWCS raw CSV ──prepare-twcs──► processed parquet ──load-twcs-sample──┐
Ticket generator (seeded) ──generate-tickets──► CSV ──ingest─────────┤──► SQLite (tickets, twcs_messages,
                                                                     │     model_runs, predictions,
SentimentEngine (RoBERTa + rules v1.2, VADER fallback) ──score───────┘     annotations, evaluation_runs)
annotation-batch ─► annotation-pack ─► human labels (annotation-status) ─► evaluate ─► κ, macro-F1, Wilson CI
export-public ─► app_data/ (synthetic demo DB + aggregate-only TWCS summary) ─► Streamlit app (9 pages)
```

| Layer | Technology |
|---|---|
| Language | Python 3.12 |
| Sentiment model | `cardiffnlp/twitter-roberta-base-sentiment-latest` via Hugging Face `transformers` (pretrained, 3-class, **not fine-tuned**) |
| Fallback model | VADER (`vaderSentiment`), used automatically when torch/transformers are absent or memory is too small |
| Rule layer | `src/sentiment_agent/sentiment/dissatisfaction.py` (plain regular expressions; no model) |
| Storage | SQLite (`model_runs` and `predictions` keep every scoring run; old runs are never overwritten) |
| Analytics | pandas, scikit-learn (TF-IDF, hierarchical clustering), robust (MAD) z-scores |
| Dashboard | Streamlit 1.67 with Plotly charts, 9 pages |
| Hosting | Streamlit Community Cloud, free tier, deployed from `main` |
| Alternative hosting | Dockerfile and `render.yaml` (Render); documented but **never deployed** |
| Tests | pytest: 206 tests |

**Code layout:**
- `src/sentiment_agent/`: `sentiment/`, `twcs/`, `tickets/`, `db/`, `pipeline/`, `analytics/`, `evaluation/`;
- `app/`: the Streamlit app and its 9 views;
- `config/settings.yaml`: every threshold and seed;
- `scripts/`: verification tools.

**Public data boundary:**
- The hosted app reads only `app_data/`:
  - the synthetic demo database;
  - an aggregate-only TWCS summary;
  - counts-only annotation progress.
- `data/` (raw TWCS, the research sample, annotation sheets and keys, private evaluations) is git-ignored and never deployed.
- An assertion and a test enforce this boundary.

## 3. Datasets and preprocessing

The datasets are locked. No new datasets were sought.

### 3.1 TWCS: real data

- **Source:** Thought Vector, *Customer Support on Twitter*, Kaggle, DOI 10.34740/kaggle/dsv/8841, **CC BY-NC-SA 4.0** (non-commercial).
- **Use:** not redistributed; provenance and checksums are in [twcs_provenance.md](twcs_provenance.md).
- **Processing** (`prepare-twcs`; the raw file is never modified):
  - 2,811,774 tweets;
  - 1,537,843 customer messages;
  - brand resolved for 95.7%.
- **Research sample:** a seeded simple random sample of **6,000 conversation-opening customer tweets** (seed 20261130), dated 2017-10-01 to 2017-12-03. Handles and links are masked before anything is stored.
- **Scored distribution under v1.2** (model predictions, **not ground truth**):

  | Category | Count of 6,000 |
  |---|---|
  | positive | 642 |
  | neutral | 1,555 |
  | negative | 3,277 |
  | highly unsatisfied | 526 |

### 3.1a TWCS in ServiceNow: the full real dataset

Every eligible TWCS conversation, **786,846 records**, became an incident in a ServiceNow Personal Developer Instance. Each record is a conversation opened by a customer and answered by a support account; the frozen evaluation batch is excluded.

- **Import:** a staging table and transform map, with business rules on. 16 parts, **0 errors**.
- **Verification:** every incident was compared field by field with the source.
- **Scoring:** 1,573,692 predictions with the same model and rules v1.2.
  - About 1 million of them were run on a Colab GPU using the app's own scoring code.
  - They are identical to the laptop's results on 2,000 calibration texts and on 54,528 overlapping texts.
- **Customer sentiment** (model predictions, not ground truth):

  | Category | Share |
  |---|---|
  | Negative | 53.8% |
  | Neutral | 25.5% |
  | Positive | 12.1% |
  | Highly unsatisfied | 8.6% |

  That is **62.3% dissatisfied**, consistent with the 6,000-tweet sample.
- **Privacy:** the records stay private (`data/`); only aggregates are reported.

Details, the problems fixed (encoding, emoji field limits, a missing index) and the app's behaviour at this scale are in [ITSM_PLATFORM.md](ITSM_PLATFORM.md).

### 3.2 Synthetic ITSM tickets: demonstration only

- **What:** 1,000 ServiceNow-style incidents from a seeded, deterministic generator ([synthetic_tickets.md](synthetic_tickets.md)), with 3 injected incident waves.
- **Comments:** 887 tickets carry a customer comment. The 113 without one are shown as *no feedback*, and every dissatisfaction share uses 887 as its denominator.
- **Scored texts:** 1,887 in total (1,000 descriptions + 887 comments).
- **Not for accuracy claims:** the links between sentiment, SLA, reopen and priority were **built into the generator**, so they are a demonstration, not findings.

### 3.3 Evaluation batch: future human ground truth

- **Batch:** `twcs_batch_20261130`, 500 tweets from the research sample:
  - 300 random, which represent the frame;
  - 200 enriched with hard or rare cases, for error analysis only.
- **Pilot:** rows 1–50, discussed by the annotators and excluded from reported figures.
- **Main round:** 268 random + 182 enriched.
- **Status:** the batch and both blinded sheets are frozen. They have not been labelled.

## 4. Classification and escalation methodology

1. **Model.** RoBERTa gives positive, neutral or negative with probabilities. It is used as-is.
2. **Rule layer** (`dissatisfaction-rules-v1.2`). It applies **only to texts the model labels negative**. It escalates to **highly unsatisfied** on:
   - **one decisive cue:**
     - strong profanity;
     - shouting (capitals, or a run of angry emoji);
     - a threat to leave, escalate or take action;
     - explicitly intense wording ("extremely disappointed");
   - **or at least 3 supporting cues together:**
     - p(negative) ≥ 0.85;
     - harsh words;
     - strict repeated-contact evidence;
     - exclamation runs;
     - mild profanity.

   Every escalation stores its **reasons**, which the app shows.
3. **Needs review.** A separate display flag, which never changes a label. When the model is **not** negative but at least 2 of the v1 text signals fire, a person is prompted to look.
4. **Non-English caveat.** `likely_non_english` flags text the English model can't read reliably. The category is unchanged.
5. **Ticket ordering for follow-up** uses ITSM priority, then SLA status, then hours past SLA. Customer dissatisfaction only breaks ties, or is chosen explicitly as a sort mode.
6. **Recurring issues:** TF-IDF on normalised text, average-linkage hierarchical clustering with an automatic, most-stable cut, and a medoid as each group's representative ticket. On the synthetic data this recovers the generator's 16 issue templates. That is structure recovery on designed data, not a real-world result.
7. **Trends and anomalies:** weekly dissatisfaction share with robust (MAD) z-score flags.

**Rule history:**
- **v1:** the original rules.
- **v1.1** (2026-12-01): bug fix. Signals had been computed on non-negative texts. The fix was made before any label existed.
- **v1.2** (Phase 8): this version (§7).

## 5. The application (9 pages)

| Page | What it shows |
|---|---|
| Overview | KPIs, sentiment mix, dissatisfaction share (with feedback), attention items |
| Dissatisfaction tracker | Follow-up queue in ITSM priority and SLA order, with reasons and Needs review |
| Recurring issues | Recurring groups, each with a representative ticket, sentiment and reopen figures |
| Trends & anomalies | Weekly dissatisfaction share and flagged weeks |
| Ticket explorer | Search and case file for any ticket, including stored predictions and reasons |
| Analyse text | Scores any typed text live. Nothing is stored. **On Community Cloud this uses VADER** because of the free tier's memory limit; the page says so |
| Research | TWCS aggregates only |
| Model evaluation | Annotation progress and, once complete, human-validated metrics. Currently **pending** |
| About | Method, model and rule version, data boundary, limitations |

All dashboards read **stored RoBERTa predictions**. Only live text analysis in production uses the VADER fallback.

## 6. Phase 7: AI-reference evaluation (not human validation)

**What was done:**
- Claude (claude-opus-5-5) labelled all 500 batch tweets **blind**, from a sheet holding only an item code and the masked text, under the v1 annotation guidelines.
- The labels were frozen with a SHA-256 hash before any prediction was read.
- They were then compared with the stored predictions, run 4 (rules v1.1).

**Claude's label distribution (all 500):** negative 231, neutral 103, highly unsatisfied 88, positive 66, unclear 12 (mostly non-English).

**Agreement with Claude on the main round** (unclear excluded; subsets never pooled):

| Subset | Comparison | Agreement | 95% Wilson | Macro-F1 | Cohen's κ (95% CI) |
|---|---|---|---|---|---|
| Random (n = 261) | 4 categories (system, v1.1) | 67.0% | 61.1–72.5% | 0.664 | 0.509 (0.425–0.592) |
| Random (n = 261) | 3 classes (model only) | 79.7% | 74.4–84.1% | 0.750 | 0.608 (0.515–0.695) |
| Enriched (n = 180, not representative) | 4 categories (system, v1.1) | 64.4% | 57.2–71.1% | 0.641 | 0.504 (0.401–0.600) |
| Enriched (n = 180, not representative) | 3 classes (model only) | 83.9% | 77.8–88.5% | 0.741 | 0.663 (0.547–0.765) |

**Main finding: over-escalation.**
- The v1.1 rules changed 130 of the 500 batch labels, all from negative to highly unsatisfied. Claude called 58 of these ordinary negative.
- Typical cause: `strong_negative` plus one weak cue (an "again", an exclamation mark, a single word such as "worst").

**Other findings:**
- sarcasm read as positive;
- the boundary between neutral and negative;
- non-English tweets labelled with confidence by an English model.

**Limits:**
- One AI labeller, not people.
- Claude has now read this batch. Its labels are kept private and must never reach the human annotators.
- No rule was tuned on these 500 items.
- These figures are **not** published on the Model evaluation page.

## 7. Phase 8: rules v1.2 and held-out evaluation

Full details: [MODEL_IMPROVEMENT.md](MODEL_IMPROVEMENT.md).

**What changed:**
- Only the highly unsatisfied vs negative rule changed.
- The model and its probabilities are unchanged: re-scoring reproduced every model label, with p(negative) within 5e-6.
- Needs review and the ITSM ordering are unchanged.

**Development data:**
- 400 TWCS tweets **disjoint from the evaluation batch** (seed 20261206):
  - 250 random;
  - 150 from the escalation region, which is not representative.
- Each stratum was split into **tune** and **test** halves.
- Claude labelled them blind, and the labels were hashed before any prediction was read.
- The rules were built on tune only. The test half was used **once**, after the rules were frozen.

**Held-out test results** (agreement with the AI reference; not human-validated):

| Stratum | Agreement v1.1 → v1.2 | Macro-F1 | False HU | Missed HU | Exact McNemar p |
|---|---|---|---|---|---|
| Random (n = 115) | 71.3% → 73.0% | 0.708 → 0.711 | 10 → 6 | 9 → 11 | 0.80 |
| Escalation region (n = 74) | 66.2% → 75.7% | 0.443 → 0.490 | 15 → 3 | 9 → 14 | 0.19 |

**Interpretation:**
- Neither difference is statistically significant. Every bootstrap interval includes zero.
- v1.2 trades **recall for precision** on highly unsatisfied:
  - fewer false escalations;
  - HU precision 0.52 → 0.60 (random) and 0.58 → 0.84 (escalation region);
  - more missed severe cases.

  This suits a queue where a false "highly unsatisfied" costs a lead's attention.
- **Effect on stored predictions:**
  - TWCS highly unsatisfied 1,041 → 526 of 6,000;
  - demo ticket texts 306 → 207 of 1,887.
- Sarcasm and the neutral/negative boundary were investigated but **not changed**, because the evidence was too thin.

**Residual leakage, stated openly:** the direction of the investigation came from the Phase 7 comparison on the batch. The rules themselves were built only from development data.

## 8. Planned human evaluation (pending)

Full method: [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md).

**Annotation:**
- Two annotators label the blinded batch independently under [annotation_guidelines.md](annotation_guidelines.md).
- A pilot comes first, then the independent main round.
- `annotation-status` checks progress and file integrity without computing any result.

**Reporting:**
- **Agreement:** Cohen's κ with bootstrap CI, a confusion matrix and per-category agreement.
- **Accuracy:** against the gold labels (agreed items, optionally adjudicated), with a Wilson CI, macro P/R/F1 and per-class figures.
- **Scope:** for the 4-category system and the 3-class model separately, with the random and enriched subsets never pooled.

**Safeguards:**
- Metrics are produced only when labelling is complete.
- A partial run is marked preliminary and can't be published.
- The leakage check records which run was evaluated.

## 9. Deployment and verification

**Production:** Streamlit Community Cloud (free, ₹0), deployed from `main`.
- Changes to shared Python modules need a **Reboot app** from the dashboard.
- Steps: [DEPLOYMENT.md](DEPLOYMENT.md).

**Verification:** `scripts/smoke_e2e.py` runs a real browser against the public URL. Latest run after the Phase 8 deployment:
- 9/9 pages ok, 0 exceptions;
- no horizontal overflow at 375 px;
- 0 cross-origin requests from the app's own code;
- About shows rules v1.2;
- Model evaluation shows A1 0/500, A2 0/500 and agreement Pending, with no metrics.

**History:**
- the 2026-12-01 container and readiness run (real model 18/18 canaries, memory, persistence, `pip-audit`);
- every later deployment.

Both are in [VERIFICATION.md](VERIFICATION.md).

**Tests:** 206 passing (`$env:PYTHONPATH="src"; python -m pytest -q`).

## 10. Limitations

- **No human-validated accuracy yet.** All quality figures are AI-reference agreement or model predictions.
- **Live analysis in production uses VADER,** which is much weaker than RoBERTa: 13/18 canaries, and κ = 0.29 against the transformer (2026-12-01 run). The dashboards use stored RoBERTa predictions.
- **The rules are English and Twitter-flavoured.**
  - Sarcasm is not handled.
  - Non-English text is flagged only.
- **"Highly unsatisfied" is a judgement about escalation,** so lower human agreement is expected on it.
- **v1.2 misses more severe cases than v1.1** (a recall cost).
- **Synthetic tickets** demonstrate the workflow. Ticket-domain performance is not measured.
- **The 786,846 real TWCS incidents** go through ServiceNow and the pipeline, but TWCS has no category, priority, state or SLA, so the ITSM-specific analytics have nothing to work with.
- **At that scale (local mode),** two pages fail without code changes:
  - Recurring issues runs out of memory;
  - the Trends anomaly cards need a subcategory.

  Several page labels also assume the synthetic demo ([ITSM_PLATFORM.md](ITSM_PLATFORM.md) §6).
- **TWCS** is from 2017, dominated by large consumer brands, and limited to single opening tweets without conversation context.
- **Free hosting:**
  - the app sleeps after 12 hours (about 45 s to wake);
  - platform telemetry runs on the hosted page;
  - the first clustering visit is slow.
- **Licensing:**
  - TWCS is non-commercial; the user reported mentor approval on 2026-12-16 (the written reply is not in the repository);
  - the repository has no code licence yet.

## 11. Future scope

**Next and required:**
1. Complete the human annotation.
2. Run `evaluate` and `export-public`.
3. Publish the human-validated figures.

**Optional, only if the human evaluation justifies it:**
- a multilingual model for non-English text (memory cost: a second ~1 GB model);
- a validated sarcasm component;
- fine-tuning on human-labelled data;
- adapting the dashboards to real records without ITSM fields: a sparse or sampled grouping for Recurring issues, and data-aware labels;
- paid hosting for live RoBERTa analysis.

## References

- Loureiro, D. et al. (2022). *TimeLMs: Diachronic Language Models from Twitter.* The model card is `cardiffnlp/twitter-roberta-base-sentiment-latest`.
- Hutto, C. J. & Gilbert, E. (2014). *VADER: A Parsimonious Rule-based Model for Sentiment Analysis of Social Media Text.* ICWSM.
- Thought Vector. *Customer Support on Twitter.* Kaggle, DOI 10.34740/kaggle/dsv/8841, CC BY-NC-SA 4.0.
- Landis, J. R. & Koch, G. G. (1977). The measurement of observer agreement for categorical data. *Biometrics* 33(1).
