# Project Handover: Sentiment Analysis Agent (Claude Chat → Claude Code)

Handover date: 2026-12-01 (§5–10 updated 2026-12-05 to the final state: `main` at `6e7b5f7`, rules v1.2 in production).
From here on, all engineering, GitHub and deployment work happens in **Claude Code**, in this folder only:
`%USERPROFILE%\Projects\sentiment-analysis-agent`

## 1. Purpose
An HCLTech AI/ML internship project. It analyses IT service-management (ITSM) tickets and customer feedback with NLP:
- sentiment categories (positive, neutral, negative, highly unsatisfied);
- dissatisfaction tracking;
- recurring-issue discovery;
- time-based trends and anomalies;
- a public Streamlit dashboard.

It is research-oriented, so claims must be evidence-based. Model predictions are never presented as ground truth.

## 2. Mentor requirements (original brief)
- Explore free ITSM tools (e.g. a ServiceNow trial). Generate about 100 tickets, preferably 1,000.
- An AI solution that analyses ticket data, including **sentiment analysis**.
- **Charts** of sentiment results, e.g. highly unsatisfied / negative / positive.
- **SQLite** for the proof of concept. Oracle or a cloud database is for UAT/production considerations only.
- **Power BI, Tableau or Streamlit** dashboard. Streamlit was chosen.
- Explore Kaggle datasets; analyse market trends.
- The brief also lists extensions: emotion, classification, escalation risk, clustering, anomaly detection, recommendations. These are **optional** until feasibility and research value are shown.

## 3. Locked dataset decisions (do not reopen without a genuine blocker)
| Role | Dataset |
|---|---|
| Primary real data | **TWCS**: Customer Support on Twitter (Kaggle `thoughtvector/customer-support-on-twitter`), CC BY-NC-SA 4.0 |
| Demonstration data | **1,000 synthetic ServiceNow-style tickets**, generated deterministically (`src/sentiment_agent/tickets/`) |
| Evaluation ground truth | **Human-labelled TWCS subset**: batch `twcs_batch_20261130` (300 random + 200 enriched) |
| Optional | Twitter US Airline Sentiment (not a dependency) |
| Dropped | X-CI, CIViL, Jira, CFPB, BPI and all others. No more dataset hunting |

Provenance and checksums: `docs/twcs_provenance.md`, `docs/twcs_validation_log.md`.

**Rules:**
- The raw TWCS data is never committed or redistributed.
- Synthetic tickets are never used for real-world accuracy claims.

## 4. Implemented architecture
```
TWCS raw CSV ──prepare-twcs──► processed parquet ──load-twcs-sample──┐
Ticket generator (seeded) ──generate-tickets──► CSV ──ingest──────────┤──► SQLite (tickets, twcs_messages,
                                                                     │     model_runs, predictions,
SentimentEngine (RoBERTa + rules v1.2, VADER fallback) ──score───────┘     annotations, evaluation_runs)
annotation-batch ─► annotation-pack ─► human labels (annotation-status) ─► evaluate ─► metrics (κ, macro-F1, Wilson CI)
export-public ─► app_data/ (synthetic demo DB + aggregate-only TWCS summary) ─► Streamlit app (9 pages)
```

**Model:**
- `cardiffnlp/twitter-roberta-base-sentiment-latest`, pretrained, 3-class, **not fine-tuned**.
- `dissatisfaction-rules-v1.2` (Phase 8): a model-negative text becomes "highly unsatisfied" on one decisive cue (strong profanity, shouting, a threat to leave or escalate, intense wording) or on at least 3 supporting cues. v1.1 used any 2 of 7 signals. See `docs/MODEL_IMPROVEMENT.md` (development metrics against an AI reference, not human-validated).
- Needs review keeps the v1 signals and is separate from the category. Non-English texts are flagged as a caveat only.

**App pages:** Overview, Dissatisfaction tracker, Recurring issues (TF-IDF + average-linkage hierarchical, v2), Trends & anomalies (weekly, MAD z-score), Ticket explorer, Analyse text (nothing stored), Research (aggregates only), Model evaluation, About.

**CLI:** `python -m sentiment_agent <command>`, with `PYTHONPATH=src`. See README.md.

## 5. Test and verification results (current: 2026-12-05)
- **Tests:** 206 passed (`$env:PYTHONPATH="src"; python -m pytest -q`).
- **Production:** Streamlit Community Cloud at <https://sentimentanalysisagent.streamlit.app>, deployed from `main` at `e9ddf64` (rules v1.2) and verified after a dashboard reboot (`6e7b5f7`):
  - smoke test 9/9 pages, 0 exceptions;
  - 0 cross-origin requests from the app's code;
  - Model evaluation pending (A1 0/500, A2 0/500).
- **History:** the 2026-12-01 container and readiness run (real model 18/18 canaries, VADER fallback, Docker build in the old workspace, memory, persistence, `pip-audit`), then every later deployment. All in `docs/VERIFICATION.md`.
- **Accuracy:** none has been measured against human labels.
- **AI-reference development figures:** Phases 7–8 (`docs/PROJECT_REPORT.md` §6–7, `docs/MODEL_IMPROVEMENT.md`). These are agreement with Claude, not human-validated accuracy.

## 6. Known limitations
- **No human-validated accuracy yet.**
- **Live analysis in production uses VADER** (the free tier cannot hold torch). VADER is much weaker: 13/18 canaries, κ = 0.29 against the transformer. Dashboards use stored RoBERTa predictions.
- **Rules v1.2 trade recall for precision:**
  - fewer false "highly unsatisfied" escalations;
  - somewhat more missed severe cases;
  - not statistically significant on the development test half.
- **Not handled:** sarcasm. Non-English text is only flagged.
- **No per-visitor rate limiting.** Inference is serialised per process.
- **Free hosting:** the app sleeps after 12 hours; the platform and wrapper add telemetry.
- **Render/Docker path never deployed:** the production build of `Dockerfile` and `render.yaml` has never run on Render.

## 7. Docker and network restrictions in the old (cloud) workspace
- The cloud build workspace blocked Docker Hub, the PyTorch wheel index and Hugging Face.
- Verification therefore used a stand-in Ubuntu 24.04 / Python 3.12 base image, PyPI's CUDA torch and a local model copy, via the build arguments `BASE_IMAGE`, `TORCH_INDEX_URL` and `model_local`. Production defaults are unchanged.
- Docker is not used by the current (Community Cloud) deployment.

## 8. Git and GitHub status
- **GitHub repo:** `https://github.com/riyaullas/sentiment-analysis-agent` (public).
- **`main`** is pushed and deployed. Development used feature branches, fast-forwarded into `main` after approval; they remain on the remote.
- **Earlier cloud-workspace history:** kept in git-ignored `archive/sentiment-agent-dev-history.bundle`.

**Local-only data (git-ignored, never committed):**
- `data/annotations/`: the annotation batch, sheets, KEY and item codes. Keep the KEY away from annotators.
- `data/ai_evaluation/`: Phase 7 Claude labels and reports. **Never give these to the annotators.**
- `data/dev_evaluation/`: the Phase 8 development set, labels and results.
- `data/synthetic/`, `data/db/`, `data/processed/`, `data/raw/`.
- The raw TWCS master copy is `Downloads\archive (1).zip`. Extract `twcs/twcs.csv` to `data/raw/twcs/` before running `prepare-twcs` or `build-all`.

## 9. Deployment
- **Current:** Streamlit Community Cloud (free), deployed from `main`. After any push that changes Python modules, use **Reboot app** in the dashboard. Steps: `docs/DEPLOYMENT.md` §A.
- **Optional, not done:**
  - the Render Docker path (paid instance for live RoBERTa);
  - a custom domain (`sentimentanalysisagent.com`, not purchased).

  Both cost money and need the user's approval.

## 10. Remaining tasks (in order)
1. ~~**Mentor:** confirm that public, non-commercial use of TWCS aggregates is acceptable.~~ Reported approved by the user on 2026-12-16 (`docs/twcs_provenance.md` §5).
   - The full TWCS set (786,846 records) has been imported into ServiceNow and scored privately; see `docs/ITSM_PLATFORM.md`.
2. **User:** choose a code licence and add a `LICENSE` file.
3. **Human annotation** of `twcs_batch_20261130`, using `docs/ANNOTATION_HANDOVER.md` and `docs/annotation_guidelines.md`.
   - As of 2026-12-05 it is **not started**: 0/500 labels for A1 and 0/500 for A2.
   - Do the pilot first, then the independent main round.
   - Track progress with `annotation-status`.
4. Then run `evaluate` (with optional adjudication), then `export-public`, then push and reboot the app.
5. Act on the evaluation: decide on the rule layer and do the error analysis. Do not extend scope before this.

## 11. Continuing in Claude Code
Open a terminal **in this folder only** and start Claude Code:
```powershell
cd "$env:USERPROFILE\Projects\sentiment-analysis-agent"
claude
```
First session checklist, with no new development:
- `git status` is clean, and `main` matches `origin/main`.
- `git remote -v` points to `riyaullas/sentiment-analysis-agent`.
- The folder contains only this project. No files from other projects are present.
- Create a **project-local** virtual environment; never reuse another project's venv:
  `python -m venv .venv` → `.venv\Scripts\activate` → `pip install -r requirements-dev.txt` → `$env:PYTHONPATH="src"; python -m pytest -q`.
  Expect 206 passed. The model downloads on first use.

Project rules for Claude Code are in `CLAUDE.md`.
