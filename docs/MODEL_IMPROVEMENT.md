# Model Improvement: Rules v1.2 (Phase 8, 2026-12-05)

> **Development metrics only.** Every figure here compares the system with an **AI-generated reference**: labels assigned by Claude (claude-opus-5-5) to development tweets. These are not human labels. None of these figures is a human-validated accuracy, and none may be quoted as one. The human evaluation in [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md) is still the only route to a validated result.

## 1. What changed, and what did not

| | Before | After |
|---|---|---|
| Sentiment model | `cardiffnlp/twitter-roberta-base-sentiment-latest`, pretrained, not fine-tuned | **Unchanged** |
| Positive / neutral / negative | the model's label | **Unchanged** |
| Rule layer | `dissatisfaction-rules-v1.1`: a model-negative text with **any 2 of 7 signals** becomes highly unsatisfied | `dissatisfaction-rules-v1.2`: a model-negative text with **one decisive cue, or at least 3 supporting cues together** |
| Needs review | the v1 signals, ≥ 2, on non-negative labels | **Unchanged** (same signals, same threshold, separate from the category) |
| ITSM priority and SLA ordering | | **Unchanged** (the logic is the same; only the categories it reads can differ) |
| Non-English text | not detected | **Flagged as a caveat** on the Analyse page; the category is never changed |

**Decisive cues** (any one escalates):
- strong profanity;
- shouting: capitals, or a run of angry emoji;
- a threat to leave, escalate or take action: switching, cancelling, legal action, "never again", asking for a manager or supervisor, warning others not to use the service;
- explicitly intense wording, such as "extremely disappointed".

**Supporting cues** (3 needed together):
- model p(negative) ≥ 0.85;
- harsh evaluation words ("worst", "terrible", "ridiculous"…);
- strict repeated-contact evidence ("third time", "several calls", "for weeks", "still not"; "again" alone no longer counts);
- exclamation runs;
- mild profanity ("sucks", "crap", "WTF").

The code is in `sentiment/dissatisfaction.py` (`assess_intensity`) and `sentiment/language.py` (`likely_non_english`). The thresholds are in `config/settings.yaml`.

## 2. Data used, and leakage controls

- **The frozen evaluation batch was not used.** The 500 tweets of `twcs_batch_20261130` (the future human evaluation set, also labelled by Claude in Phase 7) were excluded. No rule, word list or threshold was developed, chosen or checked on them.
- **Development set:** 400 tweets from the scored TWCS research sample, drawn from the 5,500 tweets that are **not** in the batch (seed 20261206):
  - **250 random:** a simple random sample.
  - **150 escalation-region:** model-negative tweets with at least 1 v1.1 signal. This is where the rule layer decides, so it is oversampled. It is **not representative**.
- **Split:** each stratum was split 50/50 at random into **tune** (rule development) and **test** (the before/after report).
- **The test half was used once,** after the rules were frozen.
- **Labelling:** Claude labelled all 400 tweets from a blinded sheet (code and masked text only), under the v1 annotation guidelines. The labels were frozen with a SHA-256 hash before any prediction was read.
- **The rules changed; the model's probabilities did not.** v1.2 is therefore evaluated on the same stored probabilities as v1.1, and the comparison isolates the rule change.
- **Residual leakage, stated openly:** the *direction* of the investigation (over-escalation, sarcasm, neutral vs negative, non-English) came from the Phase 7 comparison on the batch. The rules themselves were built only from the tune half.
- **Private files:** the development set, its labels and the private outputs stay in git-ignored `data/dev_evaluation/`.

## 3. Results on the held-out test half (AI reference)

Items Claude labelled unclear are excluded. The random and escalation-region strata are never pooled.

### Random stratum (n = 115)

| | Agreement | 95% Wilson | Macro P | Macro R | Macro-F1 | False HU | Missed HU |
|---|---|---|---|---|---|---|---|
| v1.1 | 71.3% | 62.5–78.8% | 0.692 | 0.728 | 0.708 | 10 | 9 |
| v1.2 | 73.0% | 64.3–80.3% | 0.710 | 0.720 | 0.711 | 6 | 11 |

Per class (precision / recall / F1, v1.1 → v1.2):
- positive (n=6): 0.71 / 0.83 / 0.77, unchanged;
- neutral (n=33): 0.80 / 0.85 / 0.82, unchanged;
- negative (n=56): 0.73 / 0.68 / 0.70 → 0.72 / 0.75 / 0.74;
- highly unsatisfied (n=20): 0.52 / 0.55 / 0.54 → 0.60 / 0.45 / 0.51.

Confusion matrix (rows: AI reference; columns: system; order positive, neutral, negative, HU):

| | v1.1 | v1.2 |
|---|---|---|
| positive | 5, 1, 0, 0 | 5, 1, 0, 0 |
| neutral | 0, 28, 5, 0 | 0, 28, 5, 0 |
| negative | 2, 6, 38, **10** | 2, 6, 42, **6** |
| HU | 0, 0, 9, 11 | 0, 0, 11, 9 |

### Escalation-region stratum (n = 74; not representative)

| | Agreement | 95% Wilson | Macro P | Macro R | Macro-F1 | False HU | Missed HU |
|---|---|---|---|---|---|---|---|
| v1.1 | 66.2% | 54.9–76.0% | 0.440 | 0.450 | 0.443 | 15 | 9 |
| v1.2 | 75.7% | 64.8–84.0% | 0.523 | 0.488 | 0.490 | 3 | 14 |

- Per class: negative (n=43) 0.74 / 0.65 / 0.69 → 0.73 / 0.93 / 0.82; highly unsatisfied (n=30) 0.58 / 0.70 / 0.64 → 0.84 / 0.53 / 0.65.
- Confusion, negative row (neutral, negative, HU): 0, 28, **15** → 0, 40, **3**. HU row: 0, 9, 21 → 0, 14, 16.
- Macro averages include a neutral class with one item, which the system never gets right. That depresses the macro figures for both versions.

### Is the change meaningful?

**Paired comparison** (the same items under both versions):

| Stratum | Items changed | Fixed by v1.2 | Broken by v1.2 | Exact McNemar p | Δ agreement, 95% bootstrap | Δ macro-F1, 95% bootstrap |
|---|---|---|---|---|---|---|
| Random | 16 | 9 | 7 | 0.80 | −4.3 to +8.7 pp | −0.068 to +0.074 |
| Escalation region | 21 | 14 | 7 | 0.19 | −2.7 to +20.3 pp | −0.040 to +0.165 |

- **Not statistically significant.** The test half is small, and every interval includes zero.
- **Practically, the change does what it was meant to do:**
  - false highly unsatisfied escalations fall from 10 → 6 (random) and 15 → 3 (escalation region);
  - highly unsatisfied precision rises from 0.52 → 0.60 and 0.58 → 0.84.
- **The cost is recall:** 2 and 5 more severe tweets stay at negative.
- **HU F1 is about the same,** and agreement in the other categories is unchanged.
- **This is a precision-for-recall trade, not a free gain.** It suits a queue where a false "highly unsatisfied" label costs a lead's attention.
- **The tune half looked better** (agreement 64.8% → 74.1%; false HU 26 → 8). Part of that gain was overfitting, which is why only the test half is reported above.

## 4. Other weaknesses investigated (no category change made)

| Weakness | Finding on development data (tune half) | Decision |
|---|---|---|
| **Sarcasm read as positive** | Only 11 model-positive tune tweets, of which 4 are negative to the AI reference | Too little evidence for a rule; a sarcasm rule would risk real praise. **Not changed.** A dedicated sarcasm model or labelled data would be needed (see §5). A regression test documents the behaviour |
| **Neutral vs negative** | Relabelling low-confidence negatives (p < 0.5–0.7) as neutral did not raise agreement or macro-F1 | **Not changed.** Much of the confusion is a guideline boundary (factual problem reports), not only a model error |
| **Non-English tweets** | The model labels them mostly neutral, with confidence 0.80–0.89. The heuristic flagged 4/4 on tune and 4/6 on test, with 0 false flags. 40 of 40 sampled flags from 5,100 unused tweets were non-English (about 3% of tweets flagged) | **Caveat only.** `non_english` is set on each result, and the Analyse page says the label is unreliable. The category is unchanged, because no multilingual model is included |

## 5. Options not taken (cost and complexity)

- **A multilingual sentiment model**, such as XLM-RoBERTa sentiment, for non-English tweets. That means a second roughly 1 GB model, which the 1 GB Community Cloud host cannot hold beside the current one; or a language router with separate validation. It is not justified for about 3% of TWCS and 0% of the English-only ITSM tickets.
- **Sarcasm detection.** Published sarcasm models need their own validation. A labelled sarcasm set of a few hundred items would be needed to check precision before letting one change a label.
- **Fine-tuning on the development labels.** Rejected, for three reasons: the labels are AI-generated; 400 items are too few; and the project's stated design is a pretrained model used as-is.

## 6. Limitations

- The reference is one AI labeller, not people. Claude also designed the rules, so both reflect one reading of the guidelines. The human evaluation is the independent check.
- The development set is small: the random-stratum test half has 115 items, of which 20 are highly unsatisfied. No difference is statistically significant.
- The random development stratum has few positive tweets (9 of 250), so positive-class figures are fragile.
- The word lists are English and Twitter-flavoured. On the ITSM tickets, escalation requests ("escalate to a manager") and capitals drive the decision. Those tickets are synthetic and never used to claim accuracy.

## 7. Reproducing

- The rules and tests are in the repository: `tests/test_rules_v12.py`.
- The development scripts and private outputs are in git-ignored `data/dev_evaluation/`:
  - `00_build_devset.py`, then labelling, then `01_freeze.py`, `02_join.py`;
  - rule exploration on tune: `rules_lab.py`;
  - the one-time test evaluation: `03_test_eval.py`.
