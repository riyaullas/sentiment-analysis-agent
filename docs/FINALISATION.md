# Project Finalisation Checklist

**Status: 2026-12-18.** The full TWCS set has been imported into ServiceNow and scored ([ITSM_PLATFORM.md](ITSM_PLATFORM.md)); the user reported mentor approval of TWCS use on 2026-12-16 (Decision B). **Earlier status, 2026-12-05:** the application is feature-complete. Phase 8 (rules v1.2) is deployed and verified, and the documentation is pushed (`5e7d974`). No further development phase is planned.

**Three decisions remain open:**
1. the code licence;
2. confirmation of TWCS use;
3. human annotation.

Nothing in this file records an approval that has not been given.

## 1. Completed, with evidence

| Item | Evidence |
|---|---|
| Deployed app, 9 pages | <https://sentimentanalysisagent.streamlit.app>; `main` `e9ddf64`; smoke test 9/9 pages, 0 exceptions ([VERIFICATION.md](VERIFICATION.md), "Phase 8 deployment") |
| Sentiment pipeline (RoBERTa + rules v1.2, VADER fallback) | `src/sentiment_agent/sentiment/`; 206 tests pass |
| ITSM workflow on 1,000 synthetic tickets | [synthetic_tickets.md](synthetic_tickets.md); demonstration only |
| TWCS processing and research sample | [twcs_provenance.md](twcs_provenance.md), [twcs_validation_log.md](twcs_validation_log.md); 2,811,774 tweets processed, 6,000 sampled |
| Public data boundary | Only `app_data/` is public: synthetic data and aggregates. `data/` is git-ignored and enforced by a test |
| Human-evaluation workflow, ready to run | [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md), [ANNOTATION_HANDOVER.md](ANNOTATION_HANDOVER.md); batch frozen; `annotation-status`, `evaluate` |
| AI-reference check (Phase 7) and rule improvement (Phase 8) | [PROJECT_REPORT.md](PROJECT_REPORT.md) §6–7, [MODEL_IMPROVEMENT.md](MODEL_IMPROVEMENT.md); labelled as agreement with Claude, not accuracy |
| Real TWCS records in an actual ITSM platform | [ITSM_PLATFORM.md](ITSM_PLATFORM.md): 786,846 incidents in a ServiceNow PDI, 0 transform errors, every incident verified; 1,573,692 predictions (private) |
| Report, demo script, README | [PROJECT_REPORT.md](PROJECT_REPORT.md), [DEMO_SCRIPT.md](DEMO_SCRIPT.md), [README](../README.md) |

## 2. Decision A: code licence

**Current state:**
- There is no `LICENSE` file.
- The README states that no licence has been chosen, so all rights are reserved by default.

**Scope of a code licence:**
- **Covered:** our original code, docs and synthetic data.
- **Not covered:**
  - TWCS and anything derived from it, which stay under CC BY-NC-SA 4.0;
  - the RoBERTa model weights, which are under their own terms and are not in the repository;
  - dependencies, which carry their own licences: Apache-2.0, BSD, MIT (from installed package metadata).

**First check:** whether the internship agreement assigns ownership of work produced during the internship to HCLTech. If it does, the code can be licensed only with HCLTech's permission.

| Option | Effect |
|---|---|
| **MIT** (recommended if ownership is clear) | Anyone may reuse the code with attribution. Short, standard for portfolios, compatible with every dependency. |
| Apache-2.0 | Like MIT, plus an explicit patent grant and NOTICE handling. More formal than this project needs. |
| No licence (status quo) | The code is viewable on GitHub but not reusable. The safe default while ownership is unclear. |
| CC BY-NC-SA 4.0 for code | **Not recommended.** Creative Commons advises against CC licences for software, and the dataset's licence does not require it for code that processes data. |

**To close:**
1. Confirm ownership (internship agreement or mentor).
2. Choose the licence.
3. Add `LICENSE`, plus a README "Licences" section stating that TWCS-derived aggregates (`app_data/twcs_research_summary.json`, figures in the docs) remain CC BY-NC-SA 4.0 and non-commercial.
4. Run the tests, commit and push.

## 3. Decision B: TWCS use confirmation

**Update 2026-12-18:** the user reported on 2026-12-16 that the mentor approved full-dataset use in the private ServiceNow instance and public display of aggregates only. See [twcs_provenance.md](twcs_provenance.md) §5. The mentor's written reply is kept by the user. The text below is kept as the original checklist.

**Recorded facts** ([twcs_provenance.md](twcs_provenance.md)):
- The Kaggle page showed **CC BY-NC-SA 4.0** (captured 2026-11-27).
- It also said: "For commercial applications and use of full dataset, please contact stuart@thoughtvector.io."
- Citation: Thought Vector, *Customer Support on Twitter*, Kaggle, DOI 10.34740/kaggle/dsv/8841, Version 10.

**What CC BY-NC-SA 4.0 requires** (from the licence's standard terms, not legal advice):
- **Attribution:** credit the source, link the licence, and say if changes were made.
- **Non-commercial:** no use primarily intended for commercial advantage or monetary compensation.
- **Share-alike:** adapted material that is shared must carry the same licence.

**How the project handles it now:**
- Raw data, tweet text and IDs are never published.
- The public app and repository hold aggregates only, labelled CC BY-NC-SA 4.0 on the About and Research pages and in the summary JSON.

**The mentor needs to confirm:**
1. Does academic internship work, a personal portfolio and a public GitHub repository count as non-commercial, given that this is HCLTech work?
2. Are aggregate statistics from TWCS acceptable on the public app and in the public repository?
3. Is processing the full dataset, while publishing only aggregates of a 6,000-tweet sample, acceptable, given the page's "use of full dataset" note? Or should the dataset owner be contacted?
4. Is any HCLTech approval needed before public presentation?

**To close:**
1. Send the message (§6).
2. Record the reply, its date and who confirmed, in `twcs_provenance.md` §5 and `DEPLOYMENT.md` §6.
3. If the answer is no, make the repository private and stop the public app until it is resolved.

## 4. Decision C: human annotation

**Current state:**
- A1 0/500, A2 0/500.
- The batch and both sheets are frozen.
- `evaluate` produces no metrics until labelling is complete.

**Can be reported now, with the limitation disclosed:**
- the system design, deployment and verification;
- TWCS **prediction** distributions, as model output;
- the synthetic-ticket workflow, as a demonstration;
- the evaluation design, ready to run;
- Phase 7/8 figures, as **agreement with an AI reference** (Claude), never as accuracy or as annotator agreement.

**Cannot be reported:**
- accuracy, precision, recall or F1 against human labels;
- human inter-annotator κ;
- any statement that the rules are "validated".

**Options:**

| Option | Effort | What it supports |
|---|---|---|
| **C1. Disclose and freeze** (minimum) | none | "Human validation designed and ready, not carried out." Every figure stays AI-reference or prediction only. |
| **C2. One human annotator** (recommended realistic minimum) | about 3–4 hours for 450 main-round rows plus the 50 pilot rows | The existing `evaluate --labels <A1 sheet>` already supports one annotator: gold is marked `single` and the report says "Single annotator: inter-annotator agreement not measured". Reportable as human-labelled accuracy from **one annotator**, with no κ, random and enriched subsets separate. |
| C3. Two annotators (as designed) | about 3–4 hours each | The full method: κ, gold from agreement, the strongest claim. |

**Conditions for C2 to count as a human reference:**
- The annotator follows `annotation_guidelines.md` and sees only the A1 sheet. No predictions, app, key, Phase 7 reports or `data/ai_evaluation/` files.
- The annotator should not have read Claude's per-item labels or the private error examples. If you have, a colleague is the better annotator.
- If the annotator is the developer, say so. Their judgement is not independent of the rule design.
- Before running `export-public`, check how the Model evaluation page displays a single-annotator report (not yet verified).

**To close:**
- **C1:** nothing beyond keeping the existing disclosures. Model evaluation stays "Pending" in production.
- **C2:**
  1. Fill `…_labels_A1.csv`.
  2. Run `annotation-status`.
  3. Run `python -m sentiment_agent evaluate --labels data/annotations/twcs_batch_20261130_labels_A1.csv`.
  4. Review the report.
  5. If approved, run `export-public`, push and reboot. Then verify the evaluation page.

## 5. Complete without human annotation (if C1 is chosen)

The project can be called **complete as a deployed, documented proof of concept**, provided these limitations stay disclosed (README, report §10, About and Model evaluation pages):
- **No human-validated accuracy.**
- **AI-reference figures** are agreement with one AI labeller.
- **The synthetic tickets** demonstrate the workflow only.
- **Live analysis in production uses VADER.**

**Not complete:** the research claim that the system is accurate on real customer text.

## 6. Draft message to the mentor (not yet sent)

> **Subject:** Confirmation on TWCS dataset use: Sentiment Analysis Agent
>
> Dear [Mentor's name],
>
> The Sentiment Analysis Agent is now deployed, and before I present or share it more widely I would like your confirmation on the dataset licence.
>
> The real-data part uses the Kaggle dataset *Customer Support on Twitter* (Thought Vector, DOI 10.34740/kaggle/dsv/8841), licensed CC BY-NC-SA 4.0 (attribution, non-commercial, share-alike). The Kaggle page also says that commercial applications and "use of full dataset" require contacting the publisher.
>
> How I use it:
> - The raw data is processed locally and never published. No tweet text or IDs appear in the app or the repository.
> - The public app (sentimentanalysisagent.streamlit.app) and the public GitHub repository show aggregate statistics only, from a 6,000-tweet random sample, with the licence and source credited.
> - The application is not sold or used commercially.
>
> Could you please confirm:
> 1. whether this internship project, my portfolio and the public GitHub repository count as non-commercial use under this licence;
> 2. whether publishing aggregate statistics in the public app and repository is acceptable;
> 3. whether HCLTech needs to approve the public repository or the code licence before I present it.
>
> If any of this is not acceptable, I can make the repository private and limit the app to the synthetic ticket data.
>
> Thank you,
> [Your name]
