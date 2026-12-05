# Phase 5: Functional intelligence audit

**Date:** 2026-12-05
**Baseline:** `main` at `8ec0437`; `origin/main` is the same, and production serves this commit.
**Scope:** functionality, analytical reliability and product usefulness. The UI is out of scope.
**Status:** audit only. No code, data, model or production changes were made.

**How the evidence was produced.** Every number below comes from commands run for this audit on the local repository:
- the project `.venv`;
- `app_data/demo.db`, the same database production reads;
- the locally cached RoBERTa weights (offline; nothing downloaded);
- VADER 3.3.2.

Reproduction snippets are given with each finding. Run them from the repo root with `PYTHONPATH=src`. Nothing here is an accuracy figure: **no human labels exist yet** (A1 0/450, A2 0/450; see E1).

**Test suite at baseline:** `python -m pytest -q` gives **84 passed** (28 warnings).

---

## 1. Existing functionality

| Area | What exists | Main source |
|---|---|---|
| Sentiment model | `cardiffnlp/twitter-roberta-base-sentiment-latest`, pretrained, 3 classes. Twitter-style preprocessing masks mentions and URLs | `src/sentiment_agent/sentiment/backends.py`, `text.py` |
| Fallback | VADER lexicon. Labels use the ±0.05 compound rule; the pseudo-probabilities are a fixed transform of the compound score | `backends.py` (`VaderBackend`) |
| 4th category | "Highly unsatisfied" = model says *negative* and at least 2 of 7 transparent signals fire: strong_negative (p_neg ≥ 0.85), profanity, escalation, repeated_contact, urgency, shouting, exclamations | `sentiment/engine.py`, `sentiment/dissatisfaction.py`, `config/settings.yaml` |
| Backend choice | Production (Community Cloud) has no torch, so **live analysis uses VADER**. Dashboards show **stored RoBERTa predictions** | `runtime.py`, `app/common.py` |
| Ticket sentiment | One label per ticket: the customer comment if there is one, otherwise the ticket description | `db/schema.sql` (`ticket_sentiment` view) |
| Ticket data | 1,000 synthetic ServiceNow-style tickets (impact × urgency → priority, SLA hours, breach flag, reopen count, states, timestamps) | `tickets/generator.py`, `tickets/catalog.py`, `tickets/comments.py` |
| Dashboards | Overview KPIs and insights, tracker queue and worklist, recurring issues, trends and anomalies, ticket explorer and timeline, Analyse text, real-data insights (TWCS aggregates), model evaluation, About | `app/views/*.py`, `analytics/queries.py`, `analytics/insights.py` |
| Recurring issues | TF-IDF (1–2-grams) + k-means on summary + description; flags for volume, dissatisfaction and a sharp weekly peak | `analytics/queries.py` (`recurring_issues`), `app/views/recurring.py` |
| Anomalies | Weekly count of dissatisfied tickets; robust z (median/MAD) > 2 | `analytics/queries.py` (`anomalies`) |
| Evaluation | Blind 500-item TWCS pack: 50 pilot, then 268 random and 182 enriched evaluated. Two annotators, Cohen's κ with bootstrap CI, gold = agreed (+ optional adjudication), accuracy (Wilson CI), macro-F1, per-class P/R/F1 and a confusion matrix, per subset, with a completeness gate | `evaluation/evaluate.py`, `evaluation/metrics.py`, `evaluation/annotation.py`, `docs/annotation_guidelines.md` |
| Privacy | Public export whitelist, small-cell suppression (n < 30), masked text, no raw TWCS in the app | `pipeline/export_public.py` |

## 2. What works correctly

- **RoBERTa integration.** Labels are mapped from the model's `id2label` rather than assumed; there is a thread lock for memory; preprocessing matches the model's training. The stored predictions reproduce exactly from local weights (`PROGRESS.md`, 2026-12-03: 465/465 identical, Δp < 1e-5).
- **RoBERTa handles the hard cases reasonably.** On the probe set in S1:
  - "Thanks for nothing." → negative (0.74);
  - "Still not fixed." → negative;
  - "No response for 5 days." → negative;
  - "Not happy at all." → negative (0.88);
  - "This is my third complaint. Resolve ASAP." → **highly unsatisfied** (escalation + urgency).
- **The rule layer is transparent.** Every escalation lists its reasons, and the thresholds live in config. The rule version is stored with every prediction (`RULE_VERSION`, `model_runs`).
- **Distribution and weekly calculations.** Denominators are correct:
  - `weekly_trend` divides by weekly totals, guarding zero with NaN;
  - weeks are Monday-anchored (`W-SUN` periods). The data spans 2026-06-01 (Mon) to 2026-11-29 (Sun), so there are no partial edge weeks over the full period;
  - anomalies always use the full-period baseline, even when Trends is filtered (`app/views/trends.py`).
- **Minimum group sizes.** Overview insights require n ≥ 30 per group (`insights.MIN_GROUP_N`), and associations are labelled "not a cause".
- **Evaluation pipeline design is sound:**
  - two independent annotators, enforced: a third is rejected, and a duplicate annotator ID is rejected;
  - pilot items are excluded;
  - κ with a bootstrap CI, overall and per subset;
  - the random and enriched subsets are never pooled;
  - the completeness gate (no metrics until both annotators have finished);
  - adjudication with an agreed-only sensitivity check;
  - macro-F1 that counts predicted-but-absent classes;
  - a provenance check that all items come from one scoring run.
  - Tests: `tests/test_evaluation_workflow.py`, `tests/test_evaluation.py`.
- **Status is honest.** `run_evaluation` currently returns `awaiting_human_labels` with coverage A1 0/450 and A2 0/450. It writes nothing in that state.

## 3. Confirmed bugs

Each bug has a reproducible example. "Bug" here means behaviour that contradicts the product's own stated purpose.

### S1. "This is my third complaint. Resolve ASAP." is Positive in production. *Cause: model (VADER) + rule gating + regex gap*

**Reproduce:**
```python
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer as A
a = A(); a.polarity_scores("This is my third complaint. Resolve ASAP.")      # compound +0.103 -> positive
a.lexicon["resolve"], a.lexicon["complaint"]                              # (1.6, -1.2)
```
| Backend | Category | Scores | Signals in the text |
|---|---|---|---|
| VADER (production live) | **positive** | compound +0.103 → pN .22 / pU .22 / pP .55 | escalation, urgency (discarded) |
| RoBERTa (stored dashboards) | highly unsatisfied | pN .49 / pU .45 / pP .06 | escalation ("complaint"), urgency ("ASAP") |

**Where the problem is, layer by layer:**
1. **Sentiment model (primary cause).** VADER's general-purpose lexicon scores "resolve" as **+1.6**, higher in magnitude than "complaint" at −1.2. "third" and "ASAP" are not in the lexicon. The sum crosses the +0.05 positive threshold.
   - The same mechanism makes ordinary support requests read as positive: "Please help, laptop won't boot." scores +0.612 ("help" is +1.7).
   - It also misses sarcasm: "Thanks for nothing." is +0.440.
2. **Rule layer (amplifies the error).** `engine.py` lines 67–71 run the dissatisfaction signals **only when the model label is negative**. Here two non-model signals fire (escalation, urgency), which meets `min_signals = 2`, but they are discarded because VADER said positive. The Analyse page then shows no reasons at all.
3. **Regex gap (minor).** `REPEATED` matches "third *time*" but not "third *complaint*", "3rd ticket", "twice", "three times" or "second ticket" (S3). If repeat contact were detected, there would be 3 signals.
4. **Preprocessing:** not involved. `preprocess_for_model` leaves this text unchanged.
5. **Thresholds:** contribute only marginally. +0.103 is just above +0.05, and a wider neutral band would make it *neutral*, not negative.

**Not recommended:** hardcoding this example or adding "complaint" weight to VADER for it alone. The fixes are in §6 (R1–R3) and must be validated on the human-labelled set.

### S2. Production's live analysis and dashboards use different models without reconciling them
Analyse text uses VADER, while every dashboard shows RoBERTa (`app/common.py` `engine()`, `runtime.py`).
- The app's own measurement: VADER agrees with RoBERTa on **63.6%** (3-class) and **56.4%** (4-category) of the demo comments, and on **54.6% / 47.9%** of TWCS tweets (`evaluation/backend_agreement.py`).
- So a visitor who pastes a ticket comment shown on the dashboard can get a different label. The page does disclose that the backend is VADER, but the user-facing result is still unreliable.

**Reproduce:** run any dashboard comment through `SentimentEngine(backend=VaderBackend())`. The probe set in §2/S1 shows 13 of 21 probes changing category between backends.

### S3. The repeat-contact and escalation regexes misfire on common ITSM phrasing
**Reproduce:** `detect_signals(text, 0).reasons` (`sentiment/dissatisfaction.py`).

| Text | Fired | Expected |
|---|---|---|
| "Please cancel the meeting room booking." | escalation | none |
| "My manager approved the access request." | escalation | none |
| "I'm leaving the office at 5, can you call before?" | escalation | none |
| "Please switch to the new printer queue." | escalation | none |
| "Is the refund policy page down?" | escalation | none |
| "Never had a problem before, works great again!" | repeated_contact | none |
| "I have raised this twice already." / "I've contacted you three times." / "This is my 3rd ticket about it" / "Second ticket for this issue." | none | repeated_contact |

The model-negative gate hides most false positives today, but S1/R1 would expose them. `ESCALATION` also mixes *intent* words (manager, refund, cancel) with *intensity* adjectives (terrible, awful, worst). Those duplicate the model's own negativity, so "terrible" plus p_neg ≥ 0.85 already makes 2 signals from essentially one piece of evidence.

### A1. The headline "dissatisfied share" mixes customer feedback with problem descriptions
`ticket_sentiment` (`db/schema.sql` lines 112–125) scores the **ticket description** when there is no customer comment.
- A problem statement is negative by nature: "Account locked out", "Printer not printing".
- **Reproduce:** `Q.load_ticket_sentiment(Database("app_data/demo.db")).groupby("sentiment_field")["is_dissatisfied"].mean()`:

| Source of the label | Tickets | Dissatisfied share |
|---|---|---|
| Customer comment | 887 | **49.6%** |
| Ticket description (no comment) | 113 | **93.8%** |
| Overview KPI (mixed) | 1,000 | **55%** |

- 106 of the 549 "dissatisfied" tickets (19%) measure how severe the *issue* is, not how the *customer* feels.
- This changes every dissatisfaction KPI, the category ranking, team attention, anomalies and cluster flags.
- The UI says "read from every ticket's latest feedback", which is not true for these 113 tickets.

### A2. The SLA and reopen "associations" on the Overview are built into the generator
`tickets/generator.py` `_tone()` (lines 53–62) deliberately raises the probability of a dissatisfied tone for SLA breaches, reopens and high priority. Overview then reports (`analytics/insights.py` lines 213–237):
- "Tickets that breached their SLA were dissatisfied **71%** of the time (n=275), versus 49%…";
- "Reopened… **64%** vs 53%".

These are the generator's own parameters recovered through the model, not findings. "An association, not a cause" is true but insufficient: on synthetic data the association is **by construction**, and the page doesn't say so.

**Reproduce:** `I.overview_insights(df)` and `generator._tone`.

### T1. The follow-up "priority" ignores ITSM priority, SLA state and age
In `app/views/tracker.py` (`SORTS`, attention queue at line 43), "Priority (open first, most signals)" sorts by `is_open`, then signal count, then p_negative, then date.
- It never uses the ticket's **ITSM priority** (1 Critical … 5 Planning), whether the SLA is breached or close to breaching, the reopen count, or how long the customer has waited.
- So a P5 "Planning" ticket with three exclamation marks outranks a P1 outage with a calm comment.
- The signal count also depends on the backend (strong_negative means p ≥ 0.85, which for VADER means |compound| ≥ 0.70), so the order is not comparable between backends.

## 4. Technical weaknesses

| ID | Weakness | Evidence | Source |
|---|---|---|---|
| W1 | **VADER is a poor fit for ITSM text.** Polite request verbs (help, resolve, please, thanks) are positive; there is no sarcasm handling; "ok" → positive (+0.296); "It's not bad." → positive | probe table in S1 (VADER section) | `backends.py` |
| W2 | **No "too short or ambiguous to judge" outcome.** "ok", "?" and one-word messages get a confident-looking label. RoBERTa gives "ok" neutral 0.51 vs positive 0.38: a near tie shown as a single class | probes | `engine.py` |
| W3 | **Confidence is not calibrated.** `confidence = max(p)` from RoBERTa's softmax, and VADER's values are pseudo-probabilities. Neither has been checked against human labels | `engine.py` line 74 | — |
| W4 | **Sarcasm is not handled by either backend.** "Love waiting 3 hours on hold. Brilliant." → positive (RoBERTa 0.85, VADER 0.92) | probes | — |
| W5 | **Multi-message analysis is line-by-line only.** There is no per-customer or per-conversation aggregation, no trend within a thread, and messages from one customer are treated as independent | `app/views/analyse.py` line 88 | — |
| W6 | **Rule signals are not independent.** strong_negative and intensity words in `ESCALATION` both encode negativity, and the count treats all 7 signals as equal | S3 | `dissatisfaction.py` |
| R-1 | **The default number of groups (k = 12) merges distinct issues.** The synthetic data has 16 issue templates. One group mixes 4 templates (VPN + laptop…). Measured against the generator's `issue_key` (structural metadata, not sentiment labels): V-measure 0.909 at k=12 vs 0.975 at k=16; cosine silhouette 0.379 at k=12 vs 0.473 at k=16 | snippet R below | `queries.recurring_issues`, `recurring.py` slider default |
| R-2 | **Group identity is unstable.** k-means with seeds 0–4 gives ARI 0.73–0.84 between runs, and k=12 vs k=14 gives ARI 0.71. Group numbers (#n) are arbitrary and change with k, data or library version, so a "#7" bookmark or report can't be relied on | snippet R | same |
| R-3 | **The representative ticket is a mode, not a typical member.** The cluster summary's `example` is the first member. The view uses the most frequent short description, which works only because synthetic summaries repeat (62 unique of 1,000). Real tickets are mostly unique, so this would return an arbitrary ticket | `recurring.py` line 42, `queries.py` line 128 | — |
| R-4 | **There is no emerging-issue detection.** "Sharp peak" means at least 40% of a group's tickets fell in one week, which is a shape test on the whole period. It does not compare recent weeks with the group's own baseline, so it can't say "growing now" | `recurring.py` `flags()` | — |
| R-5 | **The first-visit delay comes from imports and cache expiry.** The clustering itself takes 1.2 s here; importing scikit-learn takes **7.4 s** cold. `tickets()` and `clusters()` are cached with `ttl=600`, so caches expire every 10 minutes and the clustering is recomputed | `app/common.py` lines 17–26 | — |
| R-6 | **Usefulness for real investigation is unproven.** The synthetic text is template-based (132 unique descriptions), so TF-IDF separates it easily. Free-text real tickets would be noisier. No real ITSM text is available (datasets are locked) | — | — |
| A-3 | **Median resolution time ignores open tickets.** `resolution_hours` is NaN for the 70 open tickets, and those are the oldest (median 68.5 days), so the median is biased downwards (survivorship) | `queries.load_ticket_sentiment`, `kpis` | — |
| A-4 | **Open tickets in the synthetic data are unrealistic.** 6% of tickets are randomly left open regardless of age (`generator.py` line 109): 70 open, 50 of them older than 30 days, the oldest 178 days, and 98.6% of open tickets breached. "Oldest open", the queue age and open-ticket monitoring all reflect this artefact. The dataset is locked, so this is a disclosure issue, not a data fix | snippet A | `generator.py` |
| A-5 | **Weekly anomalies count tickets, not shares.** This is disclosed on Trends. Because wave weeks have higher volume (85 vs median ≈ 38), the 3 flagged weeks are partly volume effects. It is acceptable while it stays disclosed | `queries.anomalies` | — |
| A-6 | **The intervals on the real-data page cover sampling error only.** The Wilson intervals on predicted dissatisfied shares ignore model error, which is unknown until E1. The page says "predictions, not human labels", but the CIs can still look like measurement precision | `app/views/research.py` | — |
| E-2 | **The evaluation measures RoBERTa only.** `_current_predictions` reads the stored TWCS run (RoBERTa). The backend production actually serves live (VADER) has no human-label evaluation, only agreement with RoBERTa | `evaluate.py` | — |
| E-3 | **There is no uncertainty on macro-F1 or per-class recall.** Only accuracy has a Wilson CI. The random subset (268) will contain few "highly unsatisfied" items, so per-class recall for that class will have very wide uncertainty, and none is reported | `metrics.summary` | — |
| E-4 | **Domain shift.** Gold labels are 2017 consumer-brand tweets, while the product targets ITSM tickets. Evaluation results will not transfer directly to ticket comments, and the synthetic tickets can't substitute | `docs/twcs_provenance.md` | — |
| E-5 | **The enriched subset was selected by the model being evaluated** (RoBERTa categories, signals and confidence). That is fine for estimating flag precision, but per-class recall from the enriched subset would be biased. Already stated in the design; the reported results must keep saying it | `annotation.py` lines 33–47 | — |

**Snippet R** (clustering quality and stability):
```python
from sklearn.metrics import adjusted_rand_score, homogeneity_completeness_v_measure
df = Q.load_ticket_sentiment(Database("app_data/demo.db"))
_, l = Q.recurring_issues(df, 12); homogeneity_completeness_v_measure(df.issue_key, l)  # (0.852, 0.975, 0.909)
[adjusted_rand_score(l, Q.recurring_issues(df, 12, seed=s)[1]) for s in range(1, 5)]   # 0.84, 0.754, 0.73, 0.819
```
**Snippet A** (open tickets): `o = df[df.is_open]; (df.opened_at.max() - o.opened_at).dt.days.describe()`. This gives median 68.5 and maximum 178.

## 5. Missing functionality

| Capability | Status | Notes |
|---|---|---|
| Signals on non-negative texts / "needs review" flag | missing | the root of S1 |
| Customer history (all tickets of one caller, sentiment over time) | missing | 387 callers; 174 have ≥ 3 tickets. **But** the generator draws each ticket's tone independently, so on demo data a history shows noise, not real customer trajectories |
| Follow-up ranking that combines priority, SLA and wait time | missing | T1 |
| Live SLA clock (time to breach for open tickets) | missing | only the stored `sla_breached` flag exists |
| Team performance view (resolution time, breach rate, reopen rate, dissatisfaction per group, with min-n and CIs) | partial | group tables exist for dissatisfaction only |
| Emerging-issue detection per group | missing | R-4 |
| Stable, labelled issue groups | missing | R-2 |
| Data import (CSV) | missing | `maxUploadSize = 1` MB and no upload UI |
| Evaluation of the VADER backend; uncertainty for F1 and recall | missing | E-2, E-3 |
| Abstain or low-confidence outcome | missing | W2 |
| Conversation-level analysis | missing | W5 |

## 6. Recommended improvements

Classification changes (R1–R3) alter predictions. Under the project rules they need a new `RULE_VERSION`, a RoBERTa rescore of the demo data (dataset untouched; predictions regenerated, which needs your approval), and validation on the human-labelled set **before** any claim of improvement.

| # | Recommendation | Fixes | Changes classification? |
|---|---|---|---|
| R1 | **Always compute and show signals**, whatever the model label. Show "signals present but model not negative → *review*" as a separate flag, without changing the category. A later, *evaluated* v2 rule may promote neutral + ≥ 2 intent signals to negative | S1, S2 (visibility) | No (R1a); yes (R1b, gated by E1) |
| R2 | **Fix the regexes with unit tests:** add repeat-contact patterns (Nth complaint or ticket, twice, N times); require a complaint context for cancel/manager/switch/leaving/refund; drop "again" when it's positive; separate *intent* signals from *intensity* words | S3, W6 | Yes (rules v1.2) |
| R3 | **A better live backend for Community Cloud.** Option (a): measure an ONNX/int8 export of the *same* RoBERTa model (about 125 MB, `onnxruntime` CPU, free) for build size, memory under the 1 GB limit, and parity with the stored predictions (target: ≥ 99% label agreement on the 887 comments). Option (b), the fallback: an ITSM-neutral VADER lexicon override ("help", "resolve", "please", "fix") and a wider neutral band, validated on gold only. Never hardcode examples | S1, S2, W1 | Yes (backend) |
| R4 | **Separate the two meanings of "dissatisfied".** Customer dissatisfaction = comment-based tickets only. Description tone is shown as "issue severity tone" or excluded. Restate the KPIs with their denominators (887 vs 1,000) | A1 | No (analytics) |
| R5 | **Synthetic-data disclosures:** say "built into the synthetic data" for the SLA and reopen associations and for open-ticket ages. Report median resolution with the open-ticket count, or a Kaplan–Meier-style "still open" note | A2, A-3, A-4 | No |
| R6 | **Transparent follow-up score:** documented weights over ITSM priority, SLA breached or time-to-breach, wait time, reopen count, repeat contact and dissatisfaction category. Show the breakdown per ticket. Rule-based, not predictive | T1 | No |
| R7 | **Recurring issues:** choose k by silhouette within a range, or use agglomerative clustering with a distance threshold; make the representative the member nearest the centroid; keep stable group IDs by matching to the previous run; precompute the groups at build or export time, so there is no sklearn import or recompute on visits; remove `ttl=600` from immutable demo data | R-1, R-2, R-3, R-5 | No |
| R8 | **Emerging issues:** per group, compare the latest 2–4 weeks with the group's trailing baseline (robust z or Poisson test), with a minimum count | R-4 | No |
| R9 | **Evaluation additions:** score the batch with VADER too and report both backends against the same gold; bootstrap CIs for macro-F1 and per-class recall; report per-class support next to every metric; keep random and enriched separate | E-2, E-3 | No |
| R10 | **Short or ambiguous outcome:** flag texts under N words, or where the top two probabilities are within δ, as "low confidence". Choose N and δ on gold, not by hand | W2, W3 | Display only, until validated |

## 7. Dependencies and implementation risks

| Item | Dependency | Risk |
|---|---|---|
| R1b, R2, R3(b), R10 thresholds | **Human labels (E1)**: 0/450 per annotator today | Tuning rules or lexicons without gold overfits author-written examples. That is exactly what the canary set warns against (`docs/VERIFICATION.md` §8) |
| R2, R1b | RoBERTa rescore of `app_data/demo.db` predictions (local, CPU; weights already cached) | Regenerates published predictions; needs your approval, a backup and a new rule version |
| R3(a) | `onnxruntime` and a one-off local ONNX export (no new download; uses the cached weights) | Community Cloud's memory limit (about 1 GB) and build time are unverified. Parity must be measured, and the app falls back to VADER if loading fails |
| R4, R5 | None | Changes headline numbers (55% → 49.6% on comment-based tickets). Needs a clear changelog note |
| R7 | None (scikit-learn is already present) | Changing k or the algorithm changes the visible groups. Precomputing them adds a build step |
| CSV import | Upload UI, schema validation, in-memory processing | **Privacy:** visitors could upload real personal data to a public app. That would need a clear notice, in-memory processing only, a size cap, and no persistence |
| E1 | Two human annotators, about 500 tweets each | The critical path: no accuracy claim is possible until it is done |

## 8. Product capabilities: feasibility

| Capability | Now, reliably? | Why |
|---|---|---|
| Customer sentiment history | **Yes, as a descriptive view** | Data exists (caller_id). Must be labelled as demo data, because synthetic tones are independent per ticket |
| Intelligent escalation | **Yes, rule-based (R1 + R6)** | Transparent and explainable. An ML escalation model needs labelled escalation outcomes, which we don't have |
| AI-generated ticket summaries | **Not now** | Needs an LLM: a paid API or a large local model, which conflicts with the ₹0, no-paid-services and no-large-download rules. A *field-based* case summary built from the ticket's own fields and timeline is feasible |
| Recommended responses | **Not now** | Same as above. Template suggestions keyed to the category and signals are feasible, but their usefulness is unvalidated |
| Ticket import and ingestion | **Feasible, medium effort** | `pipeline/ingest.py` already ingests CSV. A public upload needs the privacy controls in §7 |
| Team performance analytics | **Yes, descriptive** | Resolution, breach, reopen and dissatisfaction per group, with min-n and CIs. Warn that the synthetic team differences are generated |
| Emerging complaint detection | **Yes (R8)** | Synthetic incident waves make it demonstrable. Real-world precision is unknown |
| SLA risk estimation | **Rule-based yes; predictive no** | A time-to-breach clock is deterministic. A predicted breach probability trained on synthetic data would only learn the generator's lognormal parameters |
| Predictive analytics (dissatisfaction or churn) | **No** | Synthetic outcomes are generated from the same features (A2), so any model would be circular. Needs real ITSM outcome data, and the datasets are locked |
| External ITSM integrations (ServiceNow etc.) | **No (live API); maybe (export-format adapter)** | Needs instance credentials and a non-public deployment. A ServiceNow CSV-export column mapping for the import path is feasible |

## 9. Prioritised implementation roadmap

Each step is a separate milestone with tests. Nothing is started until you approve it.

| Priority | Milestone | Items | Changes predictions? | Gate |
|---|---|---|---|---|
| **P0** | Honest analytics | R4 (separate the two dissatisfaction meanings), R5 (generator disclosures, resolution with open tickets), regression tests asserting the denominators | No | None |
| **P0** | Visible signals | R1a: signals computed for all texts, plus a "review" flag on Analyse and in the tracker; S1 example added as a regression test of the *signals*, not of a forced label | No | None |
| **P1** | Follow-up ranking | R6 transparent follow-up score, with per-ticket breakdown and tests | No | None |
| **P1** | Recurring issues v2 | R7 (k selection, centroid representative, stable IDs, precomputed groups, no TTL) + R8 emerging-issue detection | No | Measure V-measure, silhouette, ARI and first-visit time before and after |
| **P1** | Rules v1.2 | R2 regex fixes, with a unit test per pattern | **Yes** | Your approval for the demo-DB rescore. Claims wait for E1 |
| **P2** | Live backend parity | R3(a) ONNX RoBERTa spike: size, memory, parity; ship only if it fits the platform limits | **Yes** (live only) | Parity ≥ 99% on the 887 comments; works within the Community Cloud limits |
| **P2** | Evaluation additions | R9 (VADER on gold, bootstrap F1/recall CIs, support everywhere) | No | Code now; results after E1 |
| **Blocker** | Human annotation (E1) | Two annotators complete the pack, then run `evaluate` | — | Needed before R1b, R3(b), R10 and any accuracy statement |
| **P3** | Product extensions | Customer history view, team performance view, field-based case summary, CSV import (with privacy controls) | No | P0–P1 done |
| **Not planned** | LLM summaries and responses, predictive models, live ITSM integrations | — | — | Need paid services, real outcome data or credentials |

---

## 10. Progress

**Group 1 (P0, no prediction changes): implemented** on branch `feature/phase5-honest-analytics`, not merged.
- **A1 (R4).** Customer sentiment now exists only for tickets with a customer comment.
  - The 113 tickets without one are `no_feedback`, and their description's tone is kept as `issue_tone`.
  - Every dissatisfaction share uses the 887 tickets with feedback as its denominator.
  - Overview "Dissatisfied" went from 55% to **50%** (of 887); highly unsatisfied from 277 to 269; open highly unsatisfied from 27 to 26.
  - The same three anomaly weeks are still flagged; the largest is now 26 Oct (39 of 78 with feedback).
- **A2, A-3, A-4 (R5).**
  - The SLA and reopen findings now say the association is built into the synthetic data.
  - `kpis()` reports resolved and unresolved counts next to the median resolution time.
  - The tracker's oldest-open help and the About page's known limitations describe the generator artefacts.
- **S1 (R1a).** `rule_signals` and `needs_review` (in `sentiment/dissatisfaction.py`) check the text signals whatever the model says.
  - Analyse text shows **Needs review** when the model is not negative but at least 2 signals fire; the case file and the tracker can do the same.
  - The audit example now shows "Positive · Needs review" with escalation and urgency.
  - The engine, the rules (v1.1) and all stored predictions are unchanged. On the demo comments the flag fires on 0 tickets, so the tracker option is shown but disabled.
- **Tests:** 84 → 92, all passing. Local smoke test passes.

**Group 1 completion pass** (same branch):
- **Bug found and fixed:** Trends crashed (`ValueError: Encountered all NA values`) for a period whose tickets all lack a customer comment, for example 1 Aug or 3 Oct alone. This was introduced by the feedback-only denominator. Trends now shows "No customer comments in this period", and `monthly_trend` returns NaN instead of dividing by zero.
- **Remaining labels made consistent:** the Overview inspect panel ("of its tickets with feedback"), the Recurring flag thresholds and lead cards ("N% of n with feedback"), the Trends anomaly cards and help, and the tracker queue note ("customer comment", not "latest feedback").
- **Disclosures added where the metrics appear:** the Overview inspect panel (open and SLA figures), the Overview matrix (P1–P2 effect built in), the Overview SLA readout denominator, the tracker queue (ticket ages), the Recurring "Reopened" column, and the Trends incident waves.
- **Needs review:** tracker rows show "· needs review" beside the unchanged sentiment. Tests prove that flagged and unflagged rows keep their stored category, both on `demo.db` and end-to-end (ingest → score → load).
- **Tests:** 92 → 97, all passing. The local smoke test passes.

**Group 2 (P1, core intelligence; no prediction, model, rule or dataset changes): implemented** on the same branch, not merged.
- **T1 / R6: ITSM priority ordering.**
  - New in `analytics/queries.py`:
    - `priority_rank` reads the ticket's priority field. If that field is unreadable, it uses the standard impact x urgency matrix; when neither is known it returns 9, which sorts last.
    - `add_itsm_fields` computes the SLA due time and the hours past it. Open tickets are measured at the newest timestamp in the data, because the demo data is historical. Resolved tickets are measured at resolution. On `demo.db` the computed overdue sign agrees with the generator's `sla_breached` flag on all 1,000 tickets.
    - `sort_tickets` is one sort used by both pages. It is stable (mergesort) and always breaks final ties by ticket number.
  - **Follow-up order** (the tracker default, and the attention queue) sorts by: open → ITSM priority (P1 first) → SLA breached → hours past SLA → sentiment severity → signals → ticket number. Customer dissatisfaction only breaks remaining ties, so a calm P1 outage now comes before a shouting P5 request.
  - **Customer dissatisfaction** is a separate, explicit sort mode. The tracker, the Ticket Explorer and About explain the difference between the two.
  - The Ticket Explorer gained the same sort selector. Its default stays "Newest first", so existing behaviour is unchanged.
  - Tracker rows show `P1`–`P5` and an SLA column ("Breached · 3 d over" / "Within · 5 h left").
- **R-1, R-2, R-3 / R7: recurring issues v2** (`tfidf-average-linkage-v2`).
  - Text: the summary is counted twice. Only spelling variants are merged (Wi-Fi/wifi, log in/sign in → login, e-mail → email, inflections of drop, disconnect, install and print), with no topic rules. Letters only.
  - Vectors: TF-IDF with 1–2-grams, English stop words and sublinear tf; min_df=3 and max_df=0.3 at n ≥ 200.
  - Clustering: average-linkage on cosine distance. **Auto** cuts the tree in the middle of the widest range of thresholds (0.60–0.96) that gives the same number of groups, with at most n/5 groups. This choice is unsupervised. A fixed group count (6–30) is still available.
  - Determinism: there is no random seed. Groups are numbered by size, with ties broken by the earliest ticket number. The same data always gives the same numbered groups (R-2).
  - The representative ticket is the **medoid**, the member closest to the group centre (R-3).
  - On `demo.db`, Auto gives **16 groups**:
    - Measured against the generator's `issue_key` (structural metadata, used only to check, never to tune), homogeneity, completeness and V-measure are all **1.0**. The old k-means k=12 scored V 0.909, with one group mixing 4 templates.
    - Every summary lands in exactly one group.
    - Differently worded versions of the same issue are grouped together (for example "Reports timing out" with "Database queries very slow", and "Mailbox full" with "Cannot send emails - mailbox quota").
    - Unrelated issues that share words stay apart: "slow" laptop, database and Wi-Fi; "drop" Teams and VPN; "login" password and SAP; and the VPN tickets whose descriptions mention Tableau, kept apart from the Tableau install requests.
  - This shows the method recovers the structure designed into synthetic text. It is **not** evidence about real free-text tickets (R-6 still stands).
- **R-5: first visit to Recurring.**
  - **Profiled before changing anything:** most of the first-visit time is the scikit-learn import (2.7 s warm, up to 7.4 s cold), not the clustering. The clustering takes 0.3 s with k-means and 1.1 s with v2, and v2 no longer imports `sklearn.cluster`.
  - **Fix:** `common.warm_up_grouping()` imports scikit-learn's TF-IDF and SciPy's clustering module in a background thread, once per server process, *after* the first page has rendered. Results are unchanged, because it only imports.
  - **A/B measurement** (fresh server for every run; headless Chrome; 6 runs per cell (9 without warm-up) over interleaved rounds on the same machine and day):

    | Measurement | Baseline 06674ad | v2 without warm-up | v2 + warm-up |
    |---|---|---|---|
    | Open Overview, wait 5 s, then click Recurring | 8.6–10.8 s | 7.9–11.7 s | **1.6–5.0 s** |
    | Open `/recurring` directly as the first page | 18.7–23.7 s | 18.0–21.9 s | 7.1–22.2 s |
    | Overview first load | 6.6–10.8 s | 7.9–11.3 s | 4.5–12.4 s |

    The machine was loaded that day: an earlier baseline run measured 6.96 s and 12.48 s. Compare within the table only.
  - **Not fixed:**
    - A visitor whose *first* page is Recurring still waits for the import. Precomputing groups at export time would remove this, but adds a build step and a published artefact, so it was left for later.
    - `ttl=600` was kept, because `tickets()` also serves local mode, where the database can change.
- **Tests:** 97 → 150, all passing.
  - New `tests/test_intelligence.py` (52 tests): priority parsing and matrix fallback; SLA agreement with the stored flags; follow-up order combinations; mode and tie-break determinism; sorting never changes sentiment; text normalisation; demo grouping determinism, numbering, same-issue/different-words and different-issue/shared-words pairs; the medoid belongs to its group; fixed group counts; a hand-written corpus; tiny input.
  - One AppTest: the Explorer and tracker sort selectors.
- **Limitation found by the tests:** Auto is designed for hundreds of tickets. On a 12-ticket hand-written corpus it over-splits (the n/5 cap and the threshold range don't fit tiny inputs), so that test asks for 3 groups explicitly. The similarity tree then separates the three topics correctly.
