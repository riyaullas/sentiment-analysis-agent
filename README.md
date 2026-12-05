# Sentiment Analysis Agent

An AI proof of concept for **ITSM ticket and customer-feedback sentiment analytics**. It is built as a
deployable web application: Streamlit, SQLite, Docker and Render, with support for a custom domain.

- **Sentiment:** four categories, **positive / neutral / negative / highly unsatisfied**.
  - A pretrained transformer (`cardiffnlp/twitter-roberta-base-sentiment-latest`, used as-is, not fine-tuned) gives the first three.
  - A transparent rule layer marks *highly unsatisfied* and explains why.
- **ITSM workflow:** 1,000 synthetic ServiceNow-style incidents go through ingestion → scoring → SQLite → dashboard.
- **Analytics:** sentiment distribution, a dissatisfaction tracker, recurring-issue grouping (TF-IDF + average-linkage hierarchical clustering, deterministic), weekly trends with anomaly flags, and SLA/reopen comparisons.
- **Real-data research:** the model is applied to a random sample of real customer tweets (TWCS, Kaggle).
- **Evaluation:** a blinded human-annotation workflow, Cohen's κ, and metrics reported separately for representative and enriched subsets.

## Data separation (by design)

| Data | Role | Accuracy claims? | Public site |
|---|---|---|---|
| Synthetic ITSM tickets (`data/synthetic`, `app_data/demo.db`) | Demonstration | **Never** | Yes |
| TWCS raw and research sample (`data/raw`, `data/processed`) | Real-world analysis | Only against human labels | Aggregates only |
| Human labels (`data/annotations/*_labels_*.csv`) | Ground truth | Yes | Metrics only |

Model predictions are never stored or presented as ground truth.

## Quick start (local)

```bash
pip install -r requirements-dev.txt
# place TWCS at data/raw/twcs/extracted/twcs/twcs.csv (see docs/twcs_provenance.md)
export SA_MODEL_PATH=/path/to/local/model    # optional; otherwise the model is downloaded by name
python -m sentiment_agent build-all          # prepare TWCS → tickets → DB → score → annotation batch → export
python -m pytest -q
streamlit run app/streamlit_app.py           # local mode (uses data/db/sentiment_agent.db)
SA_MODE=public streamlit run app/streamlit_app.py   # exactly what the hosted site serves
```

On Windows PowerShell, set the path variable first with `$env:PYTHONPATH="src"`.

## Commands (`python -m sentiment_agent <command>`)
- `prepare-twcs`
- `generate-tickets`
- `init-db`
- `ingest-tickets`
- `load-twcs-sample`
- `score [--target tickets|twcs|all]`
- `annotation-batch`
- `evaluate`
- `export-public`
- `build-all`

## Project layout
```
app/streamlit_app.py           web app (9 pages)
src/sentiment_agent/
  sentiment/                   backends (transformer, VADER fallback), dissatisfaction rules, engine
  twcs/prepare.py              raw TWCS → customer messages + representative sample (raw untouched)
  tickets/                     synthetic ServiceNow-style ticket generator
  db/                          SQLite schema + access layer
  pipeline/                    ingestion, scoring, public export
  analytics/                   distribution, trends, anomalies, recurring issues
  evaluation/                  annotation batches, metrics, human-vs-model evaluation
  runtime.py                   env-driven runtime (public/local, DB seeding)
app_data/                      the ONLY data shipped publicly (synthetic + aggregates)
config/settings.yaml           all parameters
docs/                          deployment, annotation guidelines, provenance, synthetic data notes
tests/                         unit, pipeline, evaluation and app smoke tests
```

## Deployment
See **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**: GitHub → Render (Docker, `render.yaml`), then custom domain and automatic HTTPS. The transformer needs about 1.3 GB RAM (measured), so use a 2 GB instance, or set `SA_BACKEND=vader` for small instances.

## Licences and attribution
- **Code:** add your chosen licence before publishing.
- **TWCS:** Thought Vector, *Customer Support on Twitter*, Kaggle, DOI 10.34740/kaggle/dsv/8841, **CC BY-NC-SA 4.0** (non-commercial). It is not redistributed here.
- **Model:** cardiffnlp/twitter-roberta-base-sentiment-latest (Loureiro et al., 2022). Check its licence on the model card before commercial use.

## Verification
- `python scripts/verify_backends.py`: real-model and fallback checks (no test doubles).
- `python scripts/smoke_e2e.py --url <app url>`: real-browser test of all 9 pages.
- Results of the 2026-12-01 production-readiness run: [`docs/VERIFICATION.md`](docs/VERIFICATION.md).
