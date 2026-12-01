# Project Progress Log — Sentiment Analysis Agent

## Locked decisions
- **TWCS:** primary real dataset.
- **1,000 synthetic ServiceNow-style tickets:** demonstration data.
- **Human-labelled TWCS subset:** ground truth.
- **Stack:** SQLite and Streamlit.
- **Sentiment categories:** positive, neutral, negative, plus highly unsatisfied (evidence-dependent).
- **Twitter US Airline Sentiment:** optional.
- **Final product:** publicly hosted web app on a custom domain (e.g. sentimentanalysisagent.com, not yet purchased). Deployment via GitHub → Render, with HTTPS.

## 2026-11-30 — Build phase, iteration 1 (complete)

| Area | Status | Evidence |
|---|---|---|
| Project structure, config, logging, CLI | Done | `src/sentiment_agent/`, `config/settings.yaml` |
| TWCS processing (raw untouched) | Done | 2,811,774 tweets; 1,537,843 customer messages; brand resolved for 95.7%; 6,000-message random research sample |
| Sentiment engine | Done | Pretrained RoBERTa (3-class) + `dissatisfaction-rules-v1.1` → 4 categories with reasons; VADER fallback |
| Synthetic ticket generator | Done | 1,000 tickets, seeded and deterministic (identical file hash across runs), 3 injected incident waves |
| SQLite schema + ingestion (validated) | Done | Tickets, TWCS, runs, predictions, annotations, evaluations; views for latest predictions and ticket sentiment |
| Batch scoring | Done | 1,887 ticket texts and 6,000 TWCS messages scored (~18–28 texts/s on 2 CPUs) |
| Analytics | Done | Distribution, tracker, TF-IDF + k-means clusters, weekly trend, MAD anomaly flags, SLA/reopen comparison |
| Evaluation workflow | Done, **awaiting human labels** | Batch `twcs_batch_20261130`: 300 random + 200 enriched, blinded; key kept separate |
| Streamlit app (9 pages) | Done | All pages pass smoke tests in public mode |
| Public data boundary | Done | `app_data/demo.db` (synthetic only, 1.1 MB) + aggregates-only TWCS JSON; enforced by an assertion and a test |
| Deployment files | Done | Dockerfile, `.dockerignore`, `render.yaml`, `.streamlit/config.toml`, `docs/DEPLOYMENT.md` |
| Tests | **23 passed** at the time (27 from the 2026-12-01 verification on) | `python -m pytest -q` |
| Production check | Done (local container-like run) | `/_stcore/health` = ok; seed-on-start works; peak RSS about 1.25 GB with transformer |

### Observed TWCS results (model predictions on a random sample, NOT ground truth)
- n = 6,000: positive 10.7%, neutral 25.9%, negative 46.0%, highly unsatisfied 17.3%.

### Not verified yet
- Docker image build: there is no Docker engine in the dev workspace. It will be verified on Render's build.
- The CPU PyTorch wheel version is resolved at build time (`torch>=2.6`); `download.pytorch.org` is not reachable from the dev workspace.

### Next
1. **User:** create a GitHub repository and push it, or connect GitHub so the assistant can push.
2. **Deploy:** Render Blueprint, then buy the domain, set DNS and verify HTTPS.
3. **Research:** two annotators label the batch, then run `evaluate` and `export-public` and redeploy.

## 2026-12-01 — GitHub handoff
- Existing repo `riyaullas/sentiment-analysis-agent` inspected: only GitHub's initial commit (README stub + Python .gitignore). Safe to build on.
- Build committed on top of it as `3cebec5` (fast-forward of `4e88b72`), 52 files, no raw data/secrets.
- Push from the build workspace refused (403): the Claude GitHub App has no access to the repo. Delivered `sentiment-agent-push.bundle` for a manual push; it is fast-forward on `main`.
- Tests: 23 passed. Docker image not yet built (to be verified on Render).

## 2026-12-01 — Production-readiness verification (details: docs/VERIFICATION.md)
- Real transformer verified: 18/18 canary polarity, edge cases, determinism, 500 live TWCS texts, 1,000 live tickets. VADER fallback verified (auto and explicit). No accuracy claimed.
- Real Dockerfile built and run (stand-in base image and PyPI torch, because Docker Hub, the PyTorch index and HF are blocked here). Non-root, read-only app, healthy in ~4 s.
- Browser E2E (Chrome via Playwright) over real HTTP/WebSocket: 9/9 pages pass in the container at 2 GB with the transformer, 1 GB with the transformer, and 512 MB with VADER.
- Memory: 2 GB OK under 5 concurrent max-size sessions (peak 1,010 MiB after the fix). Transformer OOM-killed at 512 MB → guard added.
- Persistence verified: no-disk default (image-baked data), plus disk option seed / restart / redeploy / refresh / keep-modified.
- Security: no secrets, no raw data in repo or image, pip-audit clean (89 pkgs), visitor text rendered as plain text.
- Fixed: rules v1.1 (signals only on negatives; rescored and re-exported), markdown rendering, stale disk DB, concurrent-memory doubling (inference lock), 512 MB OOM guard, disk removed from Blueprint, Dockerfile hardening. Tests 27 passed.
- Open: "highly unsatisfied" over-triggers on recurrence wording (awaiting human labels). Production build path (CPU torch, HF download, python:3.12-slim) is unverified until the first Render build. Mentor licence confirmation. GitHub push access.

## 2026-12-01 — Transfer to Claude Code (local PC)
- Handover checks passed: correct folder, only this project's files, clean tree, history `4e88b72` → `3e00c9c` → `b209eed`, `origin` = `riyaullas/sentiment-analysis-agent`.
- Local data present (git-ignored): annotation batch (500 items + KEY), 1,000 synthetic tickets, `data/db/sentiment_agent.db`. Raw TWCS zip in `Downloads` matches `docs/twcs_provenance.md` (176,772,673 bytes, SHA-256 `7ffe106c…558a`); not yet extracted to `data/raw/twcs/`.
- `archive/sentiment-agent-dev-history.bundle` verifies (head `e56f4aa`); its tree is identical to `3e00c9c`. The `3cebec5` named in the "GitHub handoff" entry above is not in this repository; the build commit on `main` is `3e00c9c` (55 files).
- Environment: project-local `.venv` on Python 3.14.6 (the only local Python; the Docker image uses 3.12). torch not installed locally.
- Tests: **27 passed** (`python -m pytest -q`). These ran on the VADER fallback only; the transformer was not exercised locally.
- Git identity set for this repository only. Pushed `main` to GitHub as a fast-forward (`4e88b72..b209eed`, no force); `main` now tracks `origin/main`.
- `app_data/demo.db` is now 1.5 MB (1.1 MB in the iteration-1 table, before later re-exports).
- Local constraints: drive C: has about 0.5 GB free (blocks extracting TWCS and installing torch); Docker is not installed.
- Next: mentor confirmation of TWCS aggregate use; then Render deployment and the live smoke test (needs the user's go-ahead).
