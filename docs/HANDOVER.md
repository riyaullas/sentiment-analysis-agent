# Project Handover: Sentiment Analysis Agent (Claude Chat → Claude Code)

Handover date: 2026-12-01. Repository state at handover: `main` = initial commit + v0.2 + this handover commit.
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

## 5. Test and verification results
- **Unit and app tests:** 27 passed.
- **Production-readiness verification:** full details in `docs/VERIFICATION.md`.
  - Real model: 18/18 canary polarity.
  - VADER fallback verified.
  - Real Dockerfile built and run.
  - All 9 pages pass in a real browser.
  - Memory: 2 GB OK under 5 concurrent sessions, peak about 1.0 GB. The transformer is OOM at 512 MB, and the app now auto-falls back to VADER there.
  - Persistence verified; `pip-audit` clean; no secrets or raw data in the repo or image.
- **No accuracy has been measured yet.** It requires the human labels.

## 6. Known limitations
- "Highly unsatisfied" over-triggers on recurrence wording ("keeps crashing", "again", "still waiting"). This is to be decided by the human-labelled evaluation, not tuned by hand.
- VADER fallback is much weaker: 13/18 canaries, κ = 0.29 against the transformer.
- No per-visitor rate limiting. Inference is serialised per process.
- **The production build path has never run:**
  - the `python:3.12-slim` base image;
  - CPU torch from `download.pytorch.org`;
  - the model download from Hugging Face at build time.
  The first Render build is its first real test.

## 7. Docker and network restrictions in the old (cloud) workspace
- The cloud build workspace blocked Docker Hub, the PyTorch wheel index and Hugging Face.
- Verification therefore used a stand-in Ubuntu 24.04 / Python 3.12 base image, PyPI's CUDA torch and a local model copy, via the build arguments `BASE_IMAGE`, `TORCH_INDEX_URL` and `model_local`. Production defaults are unchanged.
- On this computer those sites are normally reachable, so a plain `docker build .` should use the real production path. Docker Desktop is required, and has not been checked yet.

## 8. Git and GitHub status
**GitHub repo:** `https://github.com/riyaullas/sentiment-analysis-agent` (public). The remote contains only GitHub's `Initial commit` (4e88b72).

**This repository** fast-forwards the remote:
- `4e88b72` Initial commit;
- `3e00c9c` v0.2 (the full project);
- the handover commit.

**Push status:** **not pushed.** The cloud session had no write access to the repo (HTTP 403). Push from this computer:
`git push origin main`. Use your GitHub login or Git Credential Manager.

**Earlier development history:**
- Commits `8e0c0db` and `e56f4aa` were made in the cloud workspace before alignment with GitHub. They have the same final content.
- They are kept, unmerged, in `archive/sentiment-agent-dev-history.bundle`. `archive/` is git-ignored.

**Local-only data (git-ignored, not in the repo):**
- `data/annotations/`: the annotation batch, including the KEY file. Keep it away from annotators.
- `data/synthetic/`, `data/db/`.
- **Raw TWCS:** `Downloads\archive (1).zip`. Extract `twcs/twcs.csv` to `data/raw/twcs/` before running `prepare-twcs` or `build-all`.
- `data/processed/` is regenerated by `prepare-twcs` (seeded, deterministic).

## 9. Render deployment plan (see `docs/DEPLOYMENT.md`)
1. Push to GitHub.
2. Render: **New → Blueprint** using `render.yaml`:
   - Docker; `plan: standard` (1 CPU / 2 GB, new ID `1c-2g`, $25/month per Render's pricing page, December 2026);
   - Singapore region; health check `/_stcore/health`; no disk.
3. Watch the first build. Then run `python scripts/smoke_e2e.py --url https://<service>.onrender.com`.
4. Custom domain goal: **`sentimentanalysisagent.com`**, subject to availability; not purchased.
   1. Buy the domain with auto-renew and registrar lock.
   2. Add the apex and `www` domains in Render.
   3. Create exactly the DNS records Render shows, then verify; HTTPS is automatic.

## 10. Remaining tasks (in order)
1. Verify this transfer (§11).
2. Push to GitHub.
3. **Mentor:** confirm that public, non-commercial use of TWCS aggregates is acceptable.
4. Render deployment, then the smoke test on the live URL.
5. Domain purchase, DNS, HTTPS.
6. Human annotation of `twcs_batch_20261130`, using `docs/annotation_guidelines.md` and at least 2 annotators. As of 2026-12-05 it is **not started**: 0/500 labels for A1 and 0/500 for A2. Track progress with `annotation-status` (read-only; `--publish` updates the public progress counts). The full method is in `docs/EVALUATION_METHODOLOGY.md`.
7. Then run `evaluate`, then `export-public`, then push. On Community Cloud, reboot the app after the push (`docs/DEPLOYMENT.md`).
8. Act on the evaluation: rule-layer decision and error analysis. Do not extend scope before this.

## 11. Continuing in Claude Code
Open a terminal **in this folder only** and start Claude Code:
```powershell
cd "$env:USERPROFILE\Projects\sentiment-analysis-agent"
claude
```
First session checklist, with no new development:
- `git status` is clean; `git log --oneline` shows the 3 commits above.
- `git remote -v` points to `riyaullas/sentiment-analysis-agent`.
- The folder contains only this project. No files from other projects are present.
- Create a **project-local** virtual environment; never reuse another project's venv:
  `python -m venv .venv` → `.venv\Scripts\activate` → `pip install -r requirements-dev.txt` → `$env:PYTHONPATH="src"; python -m pytest -q`.
  Expect 27 passed. The model downloads on first use.

Project rules for Claude Code are in `CLAUDE.md`.
