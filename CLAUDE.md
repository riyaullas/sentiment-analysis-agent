# CLAUDE.md: Sentiment Analysis Agent

Read `docs/HANDOVER.md` first. It is the authoritative project state.

## Scope and isolation
- This folder is the **only** workspace for this project: `%USERPROFILE%\Projects\sentiment-analysis-agent`.
- Never read, modify or reuse files, repos, venvs or configs from the user's other projects. These include MedSecure Sentinel, Credit Risk Assessment Engine, Stock Portfolio Analysis and Digital Loan Management System.
- Use the project-local `.venv` only.

## Research rules
- Never fabricate results, papers, citations, metrics, checksums or command output.
- Model predictions are not ground truth. Synthetic tickets are never used for real-world accuracy claims.
- Datasets are locked: TWCS (real), 1,000 synthetic tickets (demo), human-labelled TWCS subset (evaluation). Do not search for new datasets.
- Never commit or publish raw TWCS data, tweet text, IDs or annotation keys. `data/` stays git-ignored. The public app reads only `app_data/`.
- Proposed extensions stay optional until feasibility and research value are shown. Avoid unnecessary complexity.

## Engineering
- Run tests: `$env:PYTHONPATH="src"; python -m pytest -q`. All must pass before any commit.
- CLI: `python -m sentiment_agent <command>`. Deployment: `docs/DEPLOYMENT.md`. Verification evidence: `docs/VERIFICATION.md`.
- Record progress in `PROGRESS.md`. Keep responses summarised.
- Ask the user before pushing, deploying, buying anything or changing DNS.
