# Real TWCS records in an actual ITSM platform (ServiceNow)

**Status: 2026-12-21.** The app's TWCS data now comes **from ServiceNow**: all incidents were exported through the REST API and the app's tickets were rebuilt from that export (§4a). Every eligible customer-support conversation in the real TWCS dataset, **786,846 records**, was created as an incident in a ServiceNow Personal Developer Instance (PDI). Every incident was checked field by field against the source. All 786,846 were then scored by the Sentiment Analysis Agent: 1,573,692 predictions, two per record.

This answers the mentor's requirements:
- use an actual ITSM platform;
- use ticket records generated from a real dataset rather than synthetic tickets;
- use as many records as the dataset contains.

The 1,000 synthetic tickets remain the public demo and are kept separate.

Everything here is private. The records, the private key and the scored database are under the git-ignored `data/twcs_servicenow/` and `data/db/twcs_servicenow.db`. This document holds aggregates only: no tweet text, tweet IDs or author IDs.

## 1. Approval and licence

- **Dataset:** Customer Support on Twitter (Thought Vector, Kaggle v10, DOI 10.34740/kaggle/dsv/8841), licensed CC BY-NC-SA 4.0.
- **Mentor approval, 2026-12-16** (reported by the user; recorded in [twcs_provenance.md](twcs_provenance.md) §5):
  - loading the full set into the private PDI and analysing it in the app is acceptable non-commercial academic use;
  - public material shows aggregates only.
- **GPU scoring:** the remaining texts were scored on Google Colab (§5). That meant uploading the masked tweet text, with only our pseudonymous record keys, to the user's private Google Drive. The user decided on 2026-12-18 that this use was theirs to make. The Drive copy is the user's to delete.

## 2. Which records

**Source**
- `twcs.csv` from the Kaggle v10 archive, with checksums matching [twcs_provenance.md](twcs_provenance.md).
- 2,811,774 tweets in 798,197 conversations.

**One incident per conversation that:**
- starts with a customer tweet that has no parent in the file;
- contains at least one company reply.

**Excluded**

| Reason | Conversations |
|---|---|
| Opened by a company account | 8,650 |
| Fragment: no root customer tweet in the file | 2,201 |
| Root tweet is in the frozen 500-tweet evaluation batch | 500 |

That leaves **786,846 records**. The evaluation batch stays independent: none of its 500 tweets is a record.

**Flags (kept in the private key file, not filters)**

| Flag | Records |
|---|---|
| Also in the earlier 6,000-tweet research sample | 5,500 |
| Also in the Phase 8 development set | 400 |
| Likely non-English | 25,190 |
| Opened before 2017-10-01 | 5,888 |

**Fields**

| ServiceNow field | Comes from |
|---|---|
| Correlation ID | A pseudonymous key, `TWCS-000001` to `TWCS-786846` |
| Opened | The customer's first tweet, in UTC |
| Description | The first tweet with handles and links masked |
| Short description | The same text, cut at a word boundary to 150 characters or fewer |
| Company | The support account that replied |
| Channel | `social` |

- **Original tweet and author IDs:** only in the private `selection_KEY_PRIVATE.csv`.
- **Fields TWCS lacks:** category, priority, impact, urgency, state, assignment and SLA are left empty, never invented. ServiceNow fills its own defaults on insert (e.g. Priority 4, State New); those are platform defaults, not data.
- **Build record:** `MANIFEST.json` has the rules, counts and a checksum for every output file.

## 3. Import into ServiceNow

**Method**
- **Staging and transform:** an import-set table and a transform map ("TWCS to Incident").
- **Coalescing on Correlation ID,** so re-imports update records rather than duplicate them.
- **Business rules on,** so incidents behave as if created in the platform.
- **Pilot first:** 18 records, including a deliberately varied set (emoji, non-Latin script, accents, quotes, the longest text). Then 16 parts of up to 50,000 records.

**Problems found and fixed**

| Problem | Fix |
|---|---|
| CSV upload read UTF-8 as Windows-1252 and corrupted emoji and accents. A UTF-8 marker didn't help | Upload as `.xlsx`, written by our converter so the text is unchanged (checked by reading every file back) |
| The XLSX reader rejected some raw emoji | Write characters above U+FFFF as XML character references. They decode to identical text |
| The pilot sized the staging columns, so long emoji-heavy texts overflowed | Widened the staging columns to 1,000 and 4,000 characters |
| The transform slowed as the table grew. The Correlation ID lookup had no index (3.1–3.9 s per lookup) | Added a database index on `task.correlation_id`. Lookups dropped to 0.31 s and throughput rose about tenfold |
| ServiceNow's 160-character short-description limit counts each run of k emoji as 4 + ⌈4k/3⌉·4 characters. 2,739 emoji-heavy short descriptions were cut, some mid-character | Derived that rule, which predicted the affected records exactly. Re-imported those 2,739, shortened at a whole character: 1,504 updated, 1,235 already equal, 0 errors. The full text was always intact in Description |

**Result**
- 16 of 16 parts transformed, **0 errors**.
- 786,846 TWCS incidents. The 18 rows ignored were the pilot records, already present.

**Verification:** every incident was compared with its staged row, and every staged part with our build files. That's every row, not a sample.
- Exactly one incident per record: 0 missing, 0 duplicates, 0 extra.
- Opened time, description, company and channel are exact.
- After the correction, all 2,739 short descriptions equal the correction file.
- The import-set numbers, the instance changes and the checksums of the scripts used are in the private `SERVICENOW_IMPORT_LOG.json`.

**Changes made in the PDI**
- a Channel choice `social`;
- the staging table and its wider columns;
- the transform map;
- the index on `task.correlation_id`;
- a scheduled "auto-transform" job, created and then deactivated without ever running.

## 4. Into the Sentiment Analysis Agent

**Database**
- The records were loaded into a separate database, `data/db/twcs_servicenow.db`, with the private config `data/twcs_servicenow/settings_twcs.yaml`.
- Same model and rules as the app. The VADER fallback is off, so every prediction comes from RoBERTa or the run stops.
- The synthetic demo database and `app_data/` are untouched.

**How fields are stored**
- The tweet is both the description and the customer comment.
- The app's database requires a category, so it holds the explicit marker `Not available (TWCS)`.
- Timestamps are stored as naive UTC (`2017-11-17T13:21:07`), like the demo data. The first load wrote a trailing `Z`, which made the app's date arithmetic fail; it was rewritten without the marker. The times are the same instants.

## 4a. Back out of ServiceNow: the app reads the exported incidents (2026-12-21)

The flow is **ServiceNow → export → Sentiment Analysis Agent**:
- **Export:** every incident whose Correlation ID starts with `TWCS-` was read through the REST Table API.
  - Fetched in 787 fixed ranges of up to 1,000 Correlation IDs, each checked for exactly the expected count and no duplicates.
  - The REST interface keeps emoji intact; the CSV list export doesn't.
  - Saved privately as `export/servicenow_incidents_full.ndjson.gz` (786,846 records, 72 MB, sha256 `8da52e34…`).
- **Checks** (`ingest_from_servicenow_export.py`):
  - all 786,846 Correlation IDs match the private key;
  - opened time, description, short description (after the §3 correction), company and channel differ from the imported files in **0** records;
  - ServiceNow's own defaults are the same on every record (State New, Priority 4, Impact 3, Urgency 3, Category "inquiry"), so they carry no information.
- **App data:** the ticket-ingest CSV is now built from the export (`ingest/twcs_tickets_from_servicenow.csv`), and `settings_twcs.yaml` points to it.
  - It is byte-identical to the CSV the predictions were computed from (same sha256), so all 1,573,692 stored predictions describe the exported text.
  - `ingest-tickets` reloaded 786,846 tickets, and `score` reported nothing pending.
- **Fields:**
  - The tweet is taken from ServiceNow's Description; ServiceNow's Short description is cut to 160 characters, so it isn't scored.
  - The only field not taken from ServiceNow is the anonymised TWCS customer ID (`caller_id`), which ServiceNow doesn't hold. It comes from the private key.
  - The ServiceNow INC number and sys_id of each record are kept in `export/servicenow_number_map_PRIVATE.csv`.
- **What this is not:** a live connection. The app doesn't call ServiceNow at run time. The records are exported in a batch and then loaded.

## 5. Scoring

The app scores two texts per record: description and customer comment. That makes **1,573,692 texts**, all with RoBERTa (`cardiffnlp/twitter-roberta-base-sentiment-latest`, revision `3216a57`, pretrained, not fine-tuned) and rules v1.2.

| Where | Texts | Notes |
|---|---|---|
| Laptop CPU (`python -m sentiment_agent score`) | 592,128 (descriptions) | About 5–16 texts/s; the processor was held near base clock by the laptop's firmware |
| Google Colab, Tesla T4 GPU | 981,564 (all 786,846 comments, 194,718 descriptions) | About 160–230 texts/s; about 1¼ hours |

**How the GPU run stayed identical to the app's own scoring**
- It ran the app's own `SentimentEngine`: same preprocessing, tokenizer settings, softmax, rounding and rules. Only the model's forward pass ran on the GPU.
- Before scoring, it re-scored 2,000 randomly chosen texts already scored on the laptop: **2,000 of 2,000 categories identical**, with probability differences of 0.000005 or less.
- 54,528 texts were scored on both while the GPU ran. **All categories are identical**, with probability differences of 0.000007 or less. The laptop's predictions were kept for those.
- Results were imported as their own model run, with the device and checksums recorded in it. Afterwards, the app's normal `score` command reported nothing pending.
- Private files are in `data/twcs_servicenow/colab/`: the export, notebook, results, and the import and validation scripts.

**Customer sentiment, from the comment prediction, all 786,846 records.** These are model predictions, not human labels.

| Category | Records | Share |
|---|---|---|
| Negative | 423,020 | 53.8% |
| Neutral | 200,983 | 25.5% |
| Positive | 95,345 | 12.1% |
| Highly unsatisfied | 67,498 | 8.6% |
| **Dissatisfied** (negative + highly unsatisfied) | **490,518** | **62.3%** |

These agree with the earlier 6,000-tweet random sample: 63% dissatisfied and 9% highly unsatisfied, with a 95% CI of 8.1–9.5%. The sample's figures were for all customer tweets, not first tweets only.

## 6. The app on the full set (local mode)

The app was run locally on the 786,846-record database and every page opened:

| Page | Result |
|---|---|
| Overview | Works. Loading all records takes about 50 s on first visit (about 760 MB in memory), then it's cached |
| Dissatisfaction tracker | Works |
| Ticket explorer | Works |
| Analyse text, Real-data insights, Model evaluation, About | Work. They don't depend on this database |
| Trends & anomalies | Charts work. **The anomaly cards fail:** they name each week's top subcategory, and TWCS has none |
| Recurring issues | **Fails:** the grouping builds a dense matrix of 786,846 × 437,209 terms (about 2.5 TiB) and runs out of memory |

The labels on several pages describe the synthetic demo, which is wrong for this data:
- "1,000 synthetic tickets";
- SLA figures shown as `nan%`;
- every ticket counted as open, because TWCS has no state.

These are display assumptions of an app built for the demo data. Fixing them, and the two failures above, needs app code changes, which haven't been made. The public app is unaffected: it serves only `app_data/`.

## 7. Limitations

- **Model predictions, not human labels.** No accuracy is claimed. The human-evaluation workflow is unchanged ([FINALISATION.md](FINALISATION.md) §4).
- **One platform only:** ServiceNow, a personal developer instance. PDIs are reclaimed after inactivity, so the incidents there are not a permanent archive. The private build files and database are.
- **TWCS lacks ITSM fields** (category, priority, state, SLA), so the ITSM-specific analytics have nothing to work with on this data.
- **About 3% of records** (25,190) are likely non-English, and the model is English-only.

## 8. Reproducing (private files, in order)

1. `data/twcs_servicenow/build_records.py`: the records, the private key, the import parts and `MANIFEST.json`.
2. `csv_to_xlsx.py`: the upload files. Then the ServiceNow import (pilot steps in `PILOT_IMPORT_STEPS.md`), and `fix_short_descriptions.py` for the correction file.
3. Export the incidents from ServiceNow (REST Table API, §4a), then run `ingest_from_servicenow_export.py`, then `python -m sentiment_agent init-db` and `ingest-tickets` with `SA_CONFIG=data/twcs_servicenow/settings_twcs.yaml`. `make_ingest_csv.py` builds the same CSV from the import files and is kept as a cross-check.
4. `python -m sentiment_agent score --target tickets` with the same config. Optionally, use the Colab route in `data/twcs_servicenow/colab/`: `export_for_colab.py`, `make_notebook.py`, then `import_colab_results.py`.
