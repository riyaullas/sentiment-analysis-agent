# Sentiment Analysis Agent

**Live app:** <https://sentimentanalysisagent.streamlit.app> (Streamlit Community Cloud, free tier)

An AI proof of concept for **ITSM ticket and customer-feedback sentiment analytics**, built for an HCLTech AI/ML internship. It runs as a deployed web app: Python, SQLite and Streamlit.

- **Sentiment:** four categories, **positive / neutral / negative / highly unsatisfied**.
  - A pretrained transformer (`cardiffnlp/twitter-roberta-base-sentiment-latest`, used as-is, not fine-tuned) gives the first three.
  - A transparent rule layer (`dissatisfaction-rules-v1.2`) raises a negative text to *highly unsatisfied* on one decisive cue or at least 3 supporting cues, and records why.
- **ITSM workflow:** 1,000 synthetic ServiceNow-style incidents go through ingestion → scoring → SQLite → dashboard.
- **Analytics:**
  - a dissatisfaction tracker in ITSM priority and SLA order, with a "Needs review" flag;
  - recurring-issue grouping (TF-IDF + hierarchical clustering);
  - weekly trends with robust anomaly flags;
  - SLA and reopen comparisons.
- **Real-data research:** the model applied to a random sample of 6,000 real customer tweets (TWCS, Kaggle).
- **Real records in an actual ITSM platform:** all 786,846 eligible TWCS customer-support conversations were imported as incidents into a ServiceNow developer instance, verified field by field, exported back through the ServiceNow REST API, and loaded from that export into the app's private database and scored (1,573,692 predictions). Private: aggregates only, see [docs/ITSM_PLATFORM.md](docs/ITSM_PLATFORM.md).
- **Evaluation:** a blinded two-annotator workflow (Cohen's κ, macro-F1, Wilson intervals). **Human labelling has not started (0/500 per annotator), so no human-validated accuracy exists yet.**

**Start here:**
- [Project report](docs/PROJECT_REPORT.md): problem, architecture, data, method, results and limitations.
- [Demo script](docs/DEMO_SCRIPT.md): a 5–7 minute walkthrough.

## Evidence levels (by design)

| Data | Role | Accuracy claims? | Public site |
|---|---|---|---|
| Synthetic ITSM tickets (`app_data/demo.db`) | Demonstration; patterns designed in | **Never** | Yes |
| TWCS research sample (real tweets) | Real-world analysis; model predictions only | Only against human labels | Aggregates only |
| TWCS → ServiceNow incidents (786,846 real records) | Real data through an actual ITSM platform; model predictions only | **No** | No (private; aggregates in docs) |
| AI-reference labels (Claude; Phases 7–8) | Development check of the rules | **No.** Agreement with an AI, not accuracy | No |
| Human labels (two annotators; pending) | Ground truth | Yes, once complete | Metrics only |

Model predictions and AI-generated labels are never presented as ground truth.

## Results so far (not human-validated)

- **Phase 7:** Claude labelled the 500-tweet evaluation batch blind. On the random subset, the 4-category system agreed with Claude on 67.0% of tweets (macro-F1 0.664), and the 3-class model on 79.7%. The main weakness found was **over-escalation** to highly unsatisfied.
- **Phase 8:** rules v1.2 were developed on 400 *other* tweets and tested once on a held-out half.
  - **False highly unsatisfied:** 10 → 6 (random stratum) and 15 → 3 (escalation region).
  - **Missed severe cases:** 9 → 11 and 9 → 14.
  - **Significance:** neither difference is statistically significant (McNemar p = 0.80, 0.19).

Details: [docs/MODEL_IMPROVEMENT.md](docs/MODEL_IMPROVEMENT.md) and [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) §6–7.

## Quick start (local, Windows PowerShell)

```powershell
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements-dev.txt
$env:PYTHONPATH="src"
python -m pytest -q                                   # 206 tests
$env:SA_MODE="public"; streamlit run app/streamlit_app.py   # exactly what the hosted site serves (app_data/ only)
```

To rebuild everything from raw data:
1. Place TWCS at `data/raw/twcs/extracted/twcs/twcs.csv` (see [docs/twcs_provenance.md](docs/twcs_provenance.md)).
2. Run `python -m sentiment_agent build-all`.
3. Run `streamlit run app/streamlit_app.py` without `SA_MODE`, so it uses `data/db/sentiment_agent.db`.

## Commands (`python -m sentiment_agent <command>`)
- `prepare-twcs`
- `generate-tickets`
- `init-db`
- `ingest-tickets`
- `load-twcs-sample`
- `score [--target tickets|twcs|all]`
- `annotation-batch`
- `annotation-pack`
- `annotation-status [--publish]`
- `evaluate`
- `export-public`
- `build-all`

## Project layout
```
app/streamlit_app.py           web app (9 pages: Overview, Tracker, Recurring, Trends, Explorer, Analyse, Research, Evaluation, About)
src/sentiment_agent/
  sentiment/                   backends (transformer, VADER fallback), rules v1.2, non-English check, engine
  twcs/prepare.py              raw TWCS → customer messages + representative sample (raw untouched)
  tickets/                     synthetic ServiceNow-style ticket generator
  db/                          SQLite schema + access layer
  pipeline/                    ingestion, scoring, public export
  analytics/                   distribution, trends, anomalies, recurring issues, ITSM ordering (queries.py)
  evaluation/                  annotation batches and status, metrics, human-vs-model evaluation
app_data/                      the ONLY data shipped publicly (synthetic demo DB + aggregates)
config/settings.yaml           all parameters
docs/                          report, demo, methodology, deployment, verification, provenance
tests/                         unit, pipeline, evaluation and app tests
```

## Deployment

**Production:** Streamlit Community Cloud, deployed from `main`.
- After a push that changes Python modules, use **Reboot app** in the dashboard.
- **Live analysis:** the free tier's memory can't hold torch, so the *Analyse text* page uses the **VADER fallback** and says so. All dashboards show the stored RoBERTa predictions.

**Alternative:** a Docker/Render path (`Dockerfile`, `render.yaml`) is documented for live RoBERTa or a custom domain, but **has never been deployed**.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Verification
- `python scripts/verify_backends.py`: real-model and fallback checks (no test doubles).
- `python scripts/smoke_e2e.py --url <app url>`: real-browser test of all 9 pages.
- [docs/VERIFICATION.md](docs/VERIFICATION.md) holds the evidence: the 2026-12-01 readiness run, then every Community Cloud deployment through Phase 8 (`e9ddf64`).

## Licences and attribution
- **Code:** no licence has been chosen yet. Until one is added, all rights are reserved by default.
- **TWCS:** Thought Vector, *Customer Support on Twitter*, Kaggle, DOI 10.34740/kaggle/dsv/8841, **CC BY-NC-SA 4.0** (non-commercial). It is not redistributed here; the public site shows aggregates only.
- **Model:** cardiffnlp/twitter-roberta-base-sentiment-latest (Loureiro et al., 2022). Check its licence on the model card before commercial use.
- **VADER:** Hutto & Gilbert (2014), `vaderSentiment`.
