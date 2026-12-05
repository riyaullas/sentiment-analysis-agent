# Evaluation Methodology: Human Labels and Model Validation

**Status (2026-12-05): annotation not started.** Both annotation sheets are prepared and verified. **0 of 500** tweets have been labelled by annotator A1 and **0 of 500** by A2. There are no agreement or accuracy figures yet, and none may be quoted until the steps in §7 are complete.

This document is the single description of how the sentiment system will be validated. Related documents:
- the annotator instructions: [annotation_guidelines.md](annotation_guidelines.md);
- the dataset's source and checksums: [twcs_provenance.md](twcs_provenance.md) and [twcs_validation_log.md](twcs_validation_log.md).

## 1. What is evaluated, and on what

| | Synthetic demo tickets | TWCS research data |
|---|---|---|
| What it is | 1,000 generated ServiceNow-style tickets ([synthetic_tickets.md](synthetic_tickets.md)) | Real customer tweets to company support accounts (Kaggle *Customer Support on Twitter*, Oct–Dec 2017, CC BY-NC-SA 4.0) |
| Used for | Demonstrating the app | Measuring accuracy |
| Accuracy claims | **Never.** Its patterns were designed in. | Only against independent human labels |

- **System under test:**
  - the pretrained `cardiffnlp/twitter-roberta-base-sentiment-latest` model, used as-is and not fine-tuned, which outputs negative, neutral or positive;
  - followed by the transparent rule layer `dissatisfaction-rules-v1.2`. It turns a model-negative text with one decisive intensity cue, or at least 3 supporting cues, into **highly unsatisfied** ([MODEL_IMPROVEMENT.md](MODEL_IMPROVEMENT.md)).
- **Sample frame:** customer conversation-opening tweets in TWCS. From these, a seeded simple random **research sample of 6,000** was drawn and scored (seed 20261130). Handles and links are masked before anything is stored.
- **Annotation batch** `twcs_batch_20261130`: 500 tweets from the research sample, in shuffled order.
  - **300 random:** a simple random sample, so it represents the frame.
  - **200 enriched:** oversampled cases that are rare or hard for the system. These are 70 the system called highly unsatisfied, 50 negatives with signals, 40 low-confidence cases and 40 the model called positive. They are **not representative** and serve error analysis only.
  - **Pilot:** the first 50 sheet rows (32 random, 18 enriched). The annotators discuss these, so they are excluded from every reported figure.
  - **Evaluated:** **268 random** and **182 enriched** tweets. The two subsets are never pooled.

## 2. Label definitions

The four categories, defined in [annotation_guidelines.md](annotation_guidelines.md) (v1):

| Label | Meaning |
|---|---|
| positive | Praise, thanks, satisfaction, relief |
| neutral | A factual question, information or request without a clear evaluation |
| negative | Clear dissatisfaction or a complaint at ordinary intensity |
| highly_unsatisfied | **Intense** dissatisfaction: anger, hostility, threats to leave or escalate, profanity aimed at the company, repeated failed contact with strong frustration. Test: "would a support lead want this escalated today because of the customer's emotional state?" |
| unclear | Not English, unresolvable sarcasm, or nothing to evaluate. **Excluded** from the gold set |

- Labels are matched regardless of case, surrounding spaces and the separator in "highly unsatisfied" (space, hyphen or underscore), because spreadsheets alter these easily.
- Any other value is rejected with its row number. It is **never** guessed (for example, "angry" is not mapped to anything).

## 3. Annotation workflow

1. **Blinding.**
   - Each annotator receives only their own sheet, `…_labels_A1.csv` or `…_labels_A2.csv`. Both sheets hold the same 500 items in the same order.
   - Each sheet has six columns: row, pilot flag, a neutral item code (`T001`…), the masked text, and empty `label`/`notes` columns. The annotators' brief is [ANNOTATION_HANDOVER.md](ANNOTATION_HANDOVER.md).
   - The sheets contain no tweet IDs, model output or subset.
   - The key (`…_KEY_…`) and the code map (`…_ITEMCODES_…`) never leave the organiser.
2. **Pilot (rows 1–50):** label independently, then compare and discuss. Any change to the guidelines is recorded as v2 **before** the main round.
3. **Main round (rows 51–500):** labelled independently, with no discussion until both annotators are finished.
4. **Progress and file checks:**
   - Run `python -m sentiment_agent annotation-status`, which is read-only. It reports, per annotator:
     - labelled items, for the pilot and main round separately;
     - invalid labels, with their row numbers;
     - accidental edits: rows deleted, added or duplicated, item codes changed, text pasted over, or rows re-sorted (harmless, because items are matched by code);
     - whether both annotators hold the same items.
   - It also reports the overall stage.
   - It computes **no** agreement or accuracy, so running it doesn't reveal results early.
5. **Protection against losing work.**
   - The status command copies every sheet that contains labels into `data/annotations/backups/`, keyed by a content hash, whenever its content changes.
   - `annotation-pack --force` refuses to run if any sheet already contains a label.
6. **Privacy.**
   - Everything under `data/` is git-ignored.
   - The public app receives only `app_data/annotation_status.json`, written by `annotation-status --publish` or `export-public`. It holds per-annotator counts and the batch composition only.
   - The public file has no item codes, row numbers, labels, text or label distributions. Distributions are withheld so that neither annotator can be influenced by the other's tally.

## 4. Annotator agreement

These are computed by `python -m sentiment_agent evaluate` on the **main round only**, matched by tweet ID through the code map:
- **Cohen's κ** over the 4 categories plus unclear, and over 3 classes (highly unsatisfied merged into negative). Each has a 95% percentile-bootstrap interval: 2,000 resamples of items, seed 20261130. Results are given overall and separately for the random and enriched subsets.
- **Raw agreement:** the share of identical labels.
- **A1 × A2 confusion matrix**, with A1 in the rows and A2 in the columns.
- **Per-category specific agreement:** 2·n(both chose c) / (n(A1 chose c) + n(A2 chose c)). This is the chance that one annotator used a category given that the other did. It is undefined, not 0, for a category neither annotator used. It shows which categories people find hard to apply.
- **Disagreement pairs:** label pairs ranked by how often the annotators split between them.
- **A local disagreement file** `reports/<batch>_disagreements_LOCAL.csv`: item IDs, both labels and the subset. It contains no text and is never published.
- **Interpretation:**
  - κ is read with its interval, not against a single cut-off. As a convention (Landis & Koch), 0.41–0.60 is moderate, 0.61–0.80 substantial and above 0.80 almost perfect.
  - If agreement on highly unsatisfied versus negative is low, the **3-class result becomes the primary result** and the 4th category is reported as exploratory.

## 5. Reference (gold) labels

- **Gold** means the main-round items on which both annotators agree, minus items labelled unclear.
- **Optional adjudication:** a third person labels only the disagreed items in `<batch>_adjudicated.csv`. The report then states its basis ("agreed + adjudicated") and adds the agreed-only accuracy as a sensitivity check.
- Without adjudication, disagreed items are excluded. This favours easier items, which inflates accuracy, and is listed under threats to validity (§8).

## 6. Model evaluation

| Comparison | Prediction | Reference |
|---|---|---|
| **4 categories (system)** | Stored category: model label + rule layer | Human gold label, same four definitions; nothing relabelled |
| **3 classes (model only)** | The model's own positive, neutral or negative output, before rules | Human gold label with highly unsatisfied merged into negative |

The model cannot output "highly unsatisfied". So the 3-class comparison isolates the model, and the gap between the two rows shows what the rule layer adds or costs. This mapping is fixed in code (`LABEL_MAPPING`, `evaluation/evaluate.py`) and written into every report.

**Metrics, per subset (never pooled):**
- accuracy, with a Wilson 95% interval;
- macro precision, macro recall and macro-F1;
- per-class precision, recall, F1 and support;
- a confusion matrix (rows are human labels, columns are predictions);
- a plain-text classification report in `reports/evaluation_classification_report.txt`.

Macro averages include every class that appears in the gold labels **or** the predictions. A class the system predicts but humans never used scores F1 = 0 rather than being dropped.

**Gates and safeguards:**
- **Completeness gate:** metrics are produced only when both annotators have labelled every main-round item. `--allow-partial` overrides this for local inspection. Such a report is marked `preliminary`, and its text report starts with "PRELIMINARY". The public export refuses it, so a partial result can never appear on the website.
- **No tuning on the evaluation sample:**
  - no rule, threshold or lexicon is changed in response to these items;
  - model outputs are never used as reference labels;
  - the enriched subset is never used to set a cut-off.
- **Leakage check:**
  - The batch key records the run that drew the batch: run 2, rules v1, 2026-11-30. Predictions are evaluated from the current stored run, run 4, rules v1.1, re-scored on 2026-12-01.
  - The report records whether these are the same run and says so when they differ.
  - **Rules v1.2 (Phase 8, 2026-12-05)** replaced v1.1 before any human label existed. It was developed and tested only on 400 other TWCS tweets with AI-reference labels; no item of this batch was used to build, choose or check it. The batch is re-scored under v1.2, which adds new runs and keeps the old ones. The model and its probabilities are unchanged, so only highly unsatisfied versus negative can differ.
  - v1.1 fixed a bug: signals had been computed for non-negative texts. The fix was made before any label existed, so it couldn't have been informed by labels. **None of the 500 batch items changed category** between the two runs (checked 2026-12-05).
- **Provenance:** the report records the model name, rule version, run ID and generation time.

## 7. Results

**Pending.** The steps to reach a result:
1. Give each annotator their own sheet and the guidelines. The sheets were prepared on 2026-12-04; this repository does not record whether they have been handed out.
2. Both annotators label the pilot, then discuss it and record any v2 guideline changes.
3. Both annotators complete the main round independently. Check progress with `annotation-status`.
4. Run `evaluate`, which writes `reports/evaluation_latest.json`, the classification report and the local disagreement file.
5. Optional: adjudicate the disagreements and run `evaluate` again.
6. Run `export-public` to publish the aggregates to the Model evaluation page, then deploy and reboot (see [DEPLOYMENT.md](DEPLOYMENT.md)).

## 8. Threats to validity and limitations

- **External validity:**
  - The data is Twitter customer support from 2017, dominated by large consumer brands, and limited to the opening tweet of each conversation.
  - Performance on ITSM tickets is **not** measured. The app's ticket data is synthetic and never evaluated.
- **Two annotators** following one written guideline. Their agreement is an upper bound on any meaningful accuracy, and their shared background may bias both in the same direction.
- **"Highly unsatisfied" is a judgement about escalation,** not a linguistic fact. Expect lower agreement on it than on the other categories.
- **Gold built from agreement only** excludes hard items and overstates accuracy, unless disagreements are adjudicated.
- **Sample size:** with 268 random tweets, the 95% interval for accuracy is at most about ±6 percentage points wide. Per-class estimates for rare classes, such as highly unsatisfied in the random subset, will be much wider.
- **The enriched subset** oversamples the system's own decisions (its highly unsatisfied, negative-with-signals, low-confidence and positive calls). Its accuracy says nothing about overall performance.
- **Rule re-score after sampling:** described in §6. It does not affect the labels, because annotators never see predictions.
- **Masking:** handles and links are replaced before annotation and scoring, and the same masked text goes to both humans and the model. Context lost by masking affects both equally.
- **Single-tweet judgement:** neither the annotators nor the model see the rest of the conversation.
