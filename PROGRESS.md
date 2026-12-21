# Project Progress Log — Sentiment Analysis Agent

## Locked decisions
- **TWCS:** primary real dataset.
- **1,000 synthetic ServiceNow-style tickets:** demonstration data.
- **Human-labelled TWCS subset:** ground truth.
- **Stack:** SQLite and Streamlit.
- **Sentiment categories:** positive, neutral, negative, plus highly unsatisfied (evidence-dependent).
- **Twitter US Airline Sentiment:** optional.
- **Final product:** publicly hosted web app on a custom domain (e.g. sentimentanalysisagent.com, not yet purchased). Deployment via GitHub → Render, with HTTPS. *Superseded 2026-12-04:* deployed free on Streamlit Community Cloud (sentimentanalysisagent.streamlit.app); Render and a custom domain remain optional and paid.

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

## 2026-12-03 — UI redesign, phase 1 (foundation)
- UI/UX audit of all 9 pages done (findings reported in session; not stored in the repo).
- Theme: separate light and dark themes in `.streamlit/config.toml` (app now follows the system setting); indigo brand accent, no longer the same red as "highly unsatisfied"; sentiment colours with at least 4.5:1 contrast in both themes. No external fonts or requests.
- `app/ui.py`: palette, readable names for sentiments, signals and table columns, shared chart style (no toolbar, flat axis labels, legends that do not overlap titles).
- Navigation: `st.navigation` with grouped pages (Monitor / Investigate / Research / More) and a URL per page. Pages moved to `app/views/`; shared data access to `app/common.py`. Analysis logic unchanged.
- Fixed: Recurring issues "Dissatisfied" column format (0.58 was shown as "1%"); four charts in Plotly's default blue.
- Tests: 27 passed (app tests now switch pages via `AppTest.switch_page`). `scripts/smoke_e2e.py` updated for the new menu but not run (Playwright not installed locally).
- Open for later phases: KPI labels cut off at laptop width, repeated demo banner, dropdown-based ticket detail.

## 2026-12-03 — Synthetic customer comments redesign (separate milestone)
- Root cause of repeated comments: the generator wrote every comment from 27 fixed sentences (14 with no variable part). There was no duplication in ingestion or scoring.
- New `tickets/comments.py`: comments composed from issue-specific phrase banks and the ticket's own facts (state, reopens, SLA, real waiting time, incident wave). Capitals and "!!!" only in the highly-unsatisfied tone. Wording is not tuned to the model.
- Separate per-ticket random stream for comment text. The main stream's draws are unchanged, so all non-comment fields, including the intended tone, are byte-identical to v0.2 (tested against `app_data/demo.db` and a recorded SHA-256).
- Before → after, 1,000 tickets, 887 with a comment:

  | Measure | Before | After |
  |---|---|---|
  | Different comments | 204 (23.0%) | 877 (98.9%) |
  | Most tickets sharing one comment | 41 | 3 |
  | Comment names its own issue | 46.8% | 99.9% |
  | Contradictions with ticket facts | 131 | 0 |

- Tests: 39 passed (12 new in `tests/test_comments.py`: identical ticket facts, determinism, diversity, tone style, context consistency).
- **Not done yet:** `app_data/demo.db` and the exports are unchanged and still show the v0.2 comments with their RoBERTa predictions. Regenerating them needs a RoBERTa rescore (torch plus a model download), which needs approval. Never rescore with VADER. The local `data/synthetic` CSV is also still the v0.2 one.

## 2026-12-03 — UI redesign, phase 2 (components)
- Components in `app/ui.py`:
  - `page_header`: title, data-source chip and subtitle. It replaces the large "Demonstration data" banner that was repeated on 5 pages; the disclaimer text is kept in the subtitle.
  - `kpi_row`: bordered KPI cards with a context line, wrapping on narrow screens.
  - Sentiment pills and signal chips.
  - `empty_state` with a progress checklist.
  - `section` headings.
- Sidebar logo and app mark (`app/assets/`, local SVGs; no external requests). Smaller h1 and KPI value sizes in the theme.
- Applied to all 9 pages:
  - KPI summary strips on Tracker, Recurring issues, Trends and Real-data insights.
  - Ticket detail rebuilt as a card with pills, signal chips and a side panel.
  - Analyse text: model-in-use and "nothing stored" badges, a multi-line summary and signal chips.
  - Model evaluation: designed "awaiting human labels" state with the 4-step progress list.
  - About: structured into "How it works" and "Data" cards.
  - Methodology moved into expanders at the top of each page.
- Checked in the browser:
  - 0 errors on all 9 pages.
  - No cut-off KPI labels at 1024 px or 1440 px.
  - Phone: title on one line, first chart about one screen down instead of two, no sideways scrolling.
  - Dark mode applied.
- Tests: 39 passed. Nothing about the data or the analysis changed.
- Next (phase 3): page-level layouts, e.g. selecting a table row to open a ticket instead of the dropdown, example lines on Analyse text, and chart text alternatives.

## 2026-12-03 — Demo data rebuilt with the new comments
- Backups of the old `app_data/demo.db`, the TWCS summary, `data/db` and the CSV are in `archive/backup-2026-12-03-before-comment-rebuild/` (git-ignored). The old `demo.db` is also in Git history.
- Installed CPU-only torch 2.15.0 in `.venv`. RoBERTa (`cardiffnlp/twitter-roberta-base-sentiment-latest`) is cached on D:. 18/18 canary polarity.
- Reproducibility check before rescoring: the local model gave exactly the stored predictions for all 465 ticket texts (same category and label; p_negative difference under 1e-5).
- Rebuild steps:
  1. `generate-tickets`
  2. `ingest-tickets`
  3. delete only the ticket `customer_comment` predictions (1,774)
  4. `score --target tickets`: 887 comments, RoBERTa, rules v1.1
  5. `export-public`

  Description and TWCS predictions were kept.
- Checks:
  - new `demo.db` comments: 877 of 887 different (was 204), at most 3 per comment (was 41);
  - all other ticket fields unchanged;
  - no TWCS rows or annotations in `demo.db`;
  - the TWCS summary changed only its `generated_at`;
  - 39 tests passed.
- Predicted ticket sentiment (model predictions, not ground truth): positive 212 → 233, neutral 203 → 221, negative 313 → 269, highly unsatisfied 272 → 277. Dissatisfied share 58.5% → 54.6%.
- 80 of the 248 negative-tone comments are predicted highly unsatisfied, through wording such as waiting times and "still". This is the known recurrence over-trigger; the human-labelled evaluation decides it, not hand-tuning.

## 2026-12-03 — Enterprise UI redesign, milestone 1: design foundation
- `app/assets/theme.css` is the single stylesheet: design tokens for colour, typography, spacing, radii and shadows, defined for light and dark, plus card, KPI, navigation, table, input, tooltip, insight, progress-step and probability-bar styles. Pages add no CSS.
- Active theme published as `<html data-sa-theme>` by a small script that reads the theme Streamlit actually renders. It therefore stays correct whichever control changed the theme.
- `.streamlit/config.toml` aligned: the theme background is the card surface (white or navy); the page canvas comes from the tokens. All text and sentiment colours are at least 4.5:1 on their surfaces.
- `app/ui.py` components: `page_header` (with section eyebrow), `card`, `chart_card`, `kpi_row` (tone accents), `insights`, `detail_list`, `quote`, `steps`, `prob_bar`, `empty_state`, and a theme switcher (wired up in milestone 2).
- Learned: `st.html` strips `<style>`, so the stylesheet is shipped once via `st.markdown(..., unsafe_allow_html=True)` in `ui.inject_theme()`.
- Tests: 47 passed. New `tests/test_ui.py` covers: tokens defined in both themes, no page-level CSS, theme key matches the bundled Streamlit frontend, contrast at least 4.5:1, Python and CSS colours consistent, HTML components escape input, readable labels.

## 2026-12-03 — Enterprise UI redesign, milestone 2: application shell
- Sidebar: brand logo, grouped navigation (Monitor / Investigate / Research / More) with the active page highlighted and marked, a footer with the theme switcher and product facts (live-analysis model, stored-prediction model, data sources, version). The sidebar stays collapsible.
- Theme switcher (Light / Dark / Auto): writes the same stored preference as Streamlit's own Settings menu, for every page path, then reloads. Verified in the browser: switching to Dark persists across a fresh load of another page while the device is in light mode.
- Page headers show their navigation section as an eyebrow, set automatically by the shell.
- Tests: 49 passed (theme-switch script covers every page path and value; page paths match the view files).

## 2026-12-03 — Enterprise UI redesign, milestone 3: executive Overview
- Two KPI rows on an even grid with coloured top edges. Service: tickets, open, SLA breach rate, open and highly unsatisfied. Sentiment mix: positive, neutral, negative and highly unsatisfied (share and count).
- "Key findings" card generated by the new `sentiment_agent.analytics.insights`, which computes descriptive statements from the data only:
  - most dissatisfied category (minimum n = 30);
  - team holding the most open highly-unsatisfied tickets;
  - dissatisfaction when the SLA was breached vs met;
  - anomalous weeks;
  - reopened vs not reopened.
  Every statement is worded as an association.
- Chart cards with plain-language descriptions: weekly tickets by sentiment (the three tallest weeks were verified to be the injected VPN, Outlook and SAP waves), sentiment distribution, 100% sentiment mix by category, dissatisfaction by assignment group (with n), SLA and reopens.
- The analytics code and data are unchanged; the new module only summarises existing results.
- Tests: 53 passed. New `tests/test_insights.py` covers the group table against raw counts, the monthly trend total, no causal wording, and small groups never reported.

## 2026-12-03 — Enterprise UI redesign, milestone 4: monitoring pages
- Shared `ui.ticket_detail`: ticket number and summary; sentiment, priority, state, SLA and reopen pills; description; full customer comment in a readable quote; facts list; signal chips. All text is escaped.
- **Dissatisfaction tracker:**
  - filter card for sentiment, team, priority, sort order and open-only;
  - KPI row;
  - a compact table with columns sized in pixels so every key column shows in full, a pinned ticket column, a signals bar, and single-row selection that opens the ticket detail (the first ticket shows by default);
  - CSV download;
  - classification and priority method, with each signal explained.
- **Recurring issues:**
  - groups described as "leads for investigation, not verified root causes";
  - transparent flags: High volume (top quarter), High dissatisfaction (at least 10 points above all tickets), Sharp peak (at least 40% in one week);
  - "Worth a look" lead cards using each group's most common summary as its typical ticket. The first ticket could be unrepresentative: the VPN group's showed a database ticket;
  - an all-groups table;
  - group inspection with weekly volume, category breakdown and a tickets table;
  - the number of groups moved under "advanced".
- **Trends & anomalies:**
  - date range and Weekly/Monthly view (monthly is aggregation only);
  - anomalies always detected on the full period, so the baseline doesn't move with the filter;
  - dissatisfied-share line with ringed anomalies and the period average;
  - volume and 100% mix charts;
  - an "Unusual weeks" card per anomaly, saying what stood out (dissatisfied count and share, dominant subcategory vs usual, volume vs median week);
  - heatmap.
- Analytics unchanged. Tests: 53 passed.

## 2026-12-03 — Enterprise UI redesign, milestone 5: investigation pages
- **Ticket explorer** is an investigation workspace:
  - search, plus filters for category, sentiment, state, priority and team;
  - result count with an active-filter badge, and "Clear filters";
  - a compact, newest-first list with a pinned ticket column and pixel column widths;
  - single-row selection opening the full ticket in a side panel (`ticket_detail(stacked=True)`), so there is no wide table to scroll.
- **Analyse text**:
  - model-in-use badge, plus a note when VADER is active (13/18 test sentences vs 18/18 for RoBERTa);
  - four fictional example messages and "All four";
  - a large input area;
  - a summary for several messages;
  - per message: the sentiment pill, the model's real three-class probabilities as a bar, and "Why this label" reproducing the engine's own logic (most likely class, then signals checked only for negative predictions, escalation at 2 or more signals), with signal chips;
  - model name and rule version on every analysis. No invented scores or explanations.
- `tests/test_app.py`: find the Analyse button by label; new tests for example loading plus explanations (4 messages) and for explorer search plus "Clear filters". `scripts/smoke_e2e.py` counts result cards via "Why this label".
- Tests: 55 passed.

## 2026-12-03 — Enterprise UI redesign, milestone 6: research pages
- **Real-data insights:**
  - KPI row;
  - a Method card: dataset, licence, sample design, n, model, rules, scoring time, interval method;
  - a "Disclosures and limitations" card: predictions not labels; Oct–Dec 2017 conversation openers only; rule-layer over-trigger; brand differences are not service quality; sampling-error-only intervals; UTC hours; no tweet text;
  - charts: distribution with 95% Wilson intervals, daily dissatisfied share (days with at least 30 messages), brands (minimum n slider, n on bars), signals fired, share by hour.
  Every figure comes from `twcs_research_summary.json`; no raw text is exposed.
- **Model evaluation workspace:**
  - the pending status and progress steps come first;
  - the annotation method is taken from `docs/annotation_guidelines.md`: 300 random + 200 enriched, blind and independent, 50-item pilot, Cohen's κ, gold set where annotators agree, 3-class result primary if κ is low;
  - "What will be reported".
  The results layout (agreement κ, accuracy with 95% CI, macro-F1, 3-class vs 4-category comparison, per-class table, confusion matrix) renders **only** when `evaluation_latest.json` exists. Nothing is invented.
- **Bug found by the new test:** charts with identical content in two cards raised `StreamlitDuplicateElementId`. Every card chart now gets a unique key.
- New test renders the results layout from an artificial report in a temporary folder (never shipped) and checks that the pending page shows no accuracy.
- Tests: 56 passed.

## 2026-12-03 — Enterprise UI redesign, milestone 7: About, accessibility, responsive, verification
- **About** rewritten as product documentation: overview, an architecture flow (data → SQLite → engine → analytics → public export → web app), how a text is classified, model information (thresholds read from `settings.yaml`), data sources, methodology, privacy, known limitations, version.
- **Honesty fix:** VADER returns pseudo-probabilities, not calibrated probabilities. Analyse text now labels them "lexicon score" and "pseudo-probabilities, not calibrated" and explains the compound-score rule. RoBERTa output keeps "probabilities" and "confidence".
- **Layout fixes from responsive testing:**
  - KPI rows get one column per card and step down to 2 and 1 columns through container queries, so an open sidebar is accounted for;
  - KPI labels and context lines wrap instead of being cut off, and cards in a row have equal heights;
  - fact lists and insight lists wrap in narrow cards, with a stacked fact list for the Recurring issues lead cards;
  - the explorer list column is wider;
  - the research sentiment axis wraps "Highly unsatisfied", and bar labels sit outside the bars.
- **Verified in the browser:**
  - all 9 pages at 375 px (phone), 768 px (tablet) and 1280 px: no errors and no page-level sideways overflow;
  - both themes;
  - 0 third-party requests (77 resources, all from the app's own origin);
  - theme switcher persistence.
- Screenshots of all 9 pages in light and dark: `docs/evidence/ui-redesign-2026-12-03/` (git-ignored, local).
- Tests: 58 passed. New checks: focus-visible, reduced motion, container-query KPI grid and wrapping rules exist; no page reads raw TWCS, processed data, the local DB or the annotation key.
- Data, analytics, engine and pipeline unchanged; `app_data/` untouched by the redesign.

## 2026-12-04 — Phase 3, step 1: evaluation methodology fixes
- Audit found problems in the not-yet-used evaluation. Fixed in `evaluation/evaluate.py` and `metrics.py`:
  - **Pilot excluded** (first 50 sheet rows, `annotation.pilot_n`, or a `<batch>_PILOT_items.csv` list) from κ and accuracy, because pilot items are discussed. Pilot κ is reported separately.
  - **Disagreements** written to a local file (`reports/<batch>_disagreements_LOCAL.csv`: IDs and labels, no text). An optional `<batch>_adjudicated.csv` may resolve only disagreed items. Results state the gold basis and give agreed-only accuracy as a sensitivity check.
  - **Validation:** label items must be in the key; duplicates are errors; more than 2 annotators is rejected (previously only the first two were silently used); coverage is reported per annotator.
  - **Completeness gate:** no metrics until both annotators have labelled every non-pilot item (`--allow-partial` marks the report partial).
  - **κ per subset** (random / enriched) with bootstrap 95% intervals.
  - The **pooled "all_items" result was removed**: random and enriched are never combined.
  - **Macro-F1** now also counts classes the model predicted but humans never used (F1 = 0).
  - **Predictions** come from the current stored TWCS run, recording its model and rule version (`rules-v1.1`); the batch key (run 2, v1) is used only for the sample type. All 500 key predictions were verified to match v1.1.
- The 500-item batch, the key and all research data are unchanged. No human labels exist; `evaluate` still reports "awaiting human labels".
- Tests: 65 passed. New `tests/test_evaluation_workflow.py` uses artificial labels only.

## 2026-12-04 — Phase 3, step 2: annotation pack
- New `python -m sentiment_agent annotation-pack --annotators A1 A2` builds blind sheets from the **existing** batch (items and order unchanged):
  - one `<batch>_labels_A#.csv` per annotator, with columns row, pilot, item code `T001…`, text, label and notes. There are no tweet IDs, model output or subset labels, so annotators can't look tweets up or be anchored;
  - `<batch>_PILOT_items.csv` (rows 1–50);
  - an item-code map kept with the key (never shared).
  It refuses to overwrite existing files and rejects name-like annotator IDs. `evaluate` translates item codes back, rejects unknown codes, and reports coverage, including for still-empty files.
- Generated the pack for `twcs_batch_20261130` in `data/annotations/` (git-ignored). Verified: 500 items in the original order, identical text, no tweet IDs, pilot = first 50 rows; the original sheet and key are unchanged (same hashes). `evaluate` reports 0 of 450 non-pilot items labelled per annotator.
- Pilot composition: 32 random + 18 enriched, so the evaluated subsets are **268 random** (still a simple random sample) and **182 enriched**.
- `docs/annotation_guidelines.md` has organiser and annotator steps: what to share and never share, short codes only, data-use rules for the masked tweets, pilot then independent main round, progress checks.
- Tests: 67 passed (pack tests use artificial data).

## 2026-12-04 — Phase 3, step 3: public export hardening
- `export-public` publishes the evaluation only through `public_evaluation()`:
  - only **complete** evaluations are published; partial or incomplete ones are not, and a stale published evaluation is removed;
  - annotators are pseudonymised (A1, A2) and only aggregates are kept (coverage counts, κ, results for the random and enriched subsets);
  - the batch name, local file names, run IDs and the disagreement table never leave the machine.
- Research summary: time cells with fewer than 30 messages are suppressed (`MIN_CELL_N`), and a `suppression` record is published. Re-exported: 3 days (8, 9 and 19 tweets) dropped from `daily`; no hours suppressed; everything else unchanged. Brands keep the existing minimum of 40.
- `app_data/` is checked against a file whitelist (`demo.db`, `twcs_research_summary.json`, `evaluation_latest.json`); any other file stops the export.
- **Bug fix:** `export-public` never closed its SQLite connections (`with sqlite3.connect()` only commits), which blocked a second export in the same process on Windows. Now wrapped in `contextlib.closing`.
- `demo.db` re-export was content-identical, so the committed bytes were kept.
- Tests: 69 passed. New `tests/test_export_privacy.py` (artificial data) covers: no tweet text or IDs, no TWCS rows or annotations in `demo.db`, small cells suppressed, pseudonymised and whitelisted evaluation, partial evaluations withdrawn, unexpected files rejected.

## 2026-12-04 — Phase 3, step 4: model consistency
- **Fixed a false claim:** Analyse text said it used "the same model and rules the dashboard uses" even when VADER was active. The subtitle now depends on the live backend; with VADER it says the dashboard's stored predictions come from RoBERTa and results can differ.
- New `evaluation/backend_agreement.py` measures how often the live VADER engine (same rules, v1.1) matches the stored RoBERTa results. Worded everywhere as agreement, not accuracy.
  - Demo comments (computed live in the app, cached): 63.6% 3-class, 56.4% 4-category (n = 887).
  - Real tweets (computed at export from local text; only the rates and a 4×4 count matrix are published as `vader_agreement` in `twcs_research_summary.json`): 54.6% 3-class, 47.9% 4-category (n = 6,000).
- The Analyse VADER note and the About limitations show these figures. Re-exported summary: only `generated_at` and `vader_agreement` changed; `demo.db` bytes kept.
- Tests: 72 passed (agreement function, export field without text, Analyse wording under VADER). Browser: Analyse and About render with no errors.

## 2026-12-04 — Phase 3, step 5: Streamlit Community Cloud readiness (₹0)
- `app/requirements.txt` (new): Community Cloud reads a dependency file next to the entrypoint before the root one. It lists the app's packages without torch/transformers; the root `requirements.txt` (Docker/local) is unchanged.
- **Bug fix:** `runtime.choose_backend` now checks that torch and transformers are importable. Without them, the runtime previously still reported "transformer", so Analyse text would have shown a RoBERTa badge while VADER actually ran. It now reports VADER with an explanatory note. No secrets or env vars are needed.
- **Verified locally:** a clean Python 3.12.16 environment (uv, on D:) with only `app/requirements.txt`: 73 tests passed; the app run from the repo root with only `SA_MODE=public` opened all 9 pages with 0 errors; VADER was auto-selected (badge, note and sidebar agree); about 230 MB memory after visiting every page (the Community Cloud minimum is 690 MB). The temporary Python and venv are in the session scratchpad; a uv shortcut it created in `~/.local/bin` was removed.
- `docs/DEPLOYMENT.md`: Community Cloud is now the recommended ₹0 path (doc facts, settings table, steps, smoke test, what was and wasn't verified). Render and buying a domain are marked optional. The GitHub repository is confirmed public.
- **Not yet done:** an actual Community Cloud deploy (needs your sign-in at share.streamlit.io).
- Tests: 73 passed (project venv and clean 3.12).

## 2026-12-04 — Phase 3, step 6: browser smoke test
- Playwright 1.65.3 installed in the Python 3.12 test environment on D: (session scratchpad). It uses the installed Chrome 158, so no browser download. `requirements-smoke.txt` added; the app's own requirements are unchanged.
- `scripts/smoke_e2e.py` now also fails on any request to another origin, and checks explorer search, the theme switch (applies and persists on a freshly loaded page) and phone width (no page-level horizontal overflow on all 9 pages at 375 px).
- **Bug found and fixed:** the favicon `page_icon=":material/insights:"` made every visitor's browser fetch an SVG from `fonts.gstatic.com`, contradicting "no third-party requests". It is now a local 2.5 KB PNG of the app mark (`app/assets/favicon.png`). A regression test forbids material page icons and CDN/font URLs.
- **Result against the local app:** all 9 pages OK; Analyse flow OK (4 results, visitor Markdown shown as text, no external image); explorer search, theme switch and persistence OK; 0 pages overflowing at 375 px; **0 external requests**; first load 4.7 s. The only console messages are Streamlit's harmless `/<page>/_stcore/health` 404 probes when a sub-page URL is opened directly.
- `docs/DEPLOYMENT.md`: how to run the smoke test against a local or deployed URL.
- Tests: 74 passed.

## 2026-12-04 — Smoke test against the Community Cloud deployment
- **Deployed:** https://sentimentanalysisagent.streamlit.app (deployed by the user). The smoke test was run against the app frame `…/~/+`, because the top-level page is Community Cloud's wrapper with the app in an iframe.
- **Script fixes, without weakening any check:**
  - The first load now uses `url + "/"`: on Community Cloud `…/~/+` without the slash redirects to an error page.
  - Element checks now wait up to 30 s for the same minimum counts, because components load lazily over the network (the tracker table mounted 1.5 s after the title).
  - The theme check now waits for the theme to change, because the switch reloads the page (3.3 s remotely).
  Localhost still passes completely.
- **Deployed result:** 9/9 pages, 0 exceptions; Analyse text works on VADER (badge and info note shown; 4 results; Markdown not rendered); explorer search, theme switch and persistence OK; 0 pages overflowing at 375 px; evaluation pending with no accuracy figures; 0 tweet-like strings on any page; data paths return Streamlit's page shell or the sign-in redirect, never files; the public repository has no data or annotation files.
- **Failing check (platform, not app):** external requests.
  - The app frame sends Streamlit usage telemetry to `data.streamlit.io` and `webhooks.fivetran.com` (anonymous ID, browser info, page URL), although `config.toml` sets `gatherUsageStats = false`.
  - The top-level wrapper loads Google Tag Manager, Google Analytics, DoubleClick, Segment, Heap and Statuspage.
  - The app's own code makes none of these requests. **The About page's privacy line ("No third-party requests") is therefore not true for visitors of the Community Cloud URL** and needs rewording; that is pending the user's decision.
- The remaining console 404s are Streamlit's `/<page>/_stcore/health` and `host-config` base-path probes (harmless).

## 2026-12-04 — Phase 4: Intelligence Lab proposal + Overview prototype (branch `feature/intelligence-lab`)
- `main` is untouched by this work and still 1 commit ahead of GitHub (`b1fe63a`, smoke test against Community Cloud; push held).
- `docs/design/intelligence_lab_proposal.md` covers:
  1. architecture audit;
  2. the "Lab" design system (warm off-white / charcoal / one safety-orange signal colour; contrast-tested; orange = needs attention);
  3. frontend architecture (`st.components.v2`, inline JS, no build step, no CDN);
  4. 3D feasibility (raw WebGL rather than Three.js);
  5. performance and deployment risks;
  6. a page-by-page plan;
  7. prototype measurements.
- **Prototype (Overview only):**
  - `app/lab/` (palette, Plotly styling, the Sentinel Core component), `app/lab/core3d.js` (raw WebGL, about 12 KB), `app/assets/lab.css` (injected only on Overview);
  - a boot sequence with real counts, shown once per session;
  - hero readouts;
  - the 3D core: its ring arcs are the real sentiment shares; pointer tilt, idle motion, analysis state, SVG fallback, reduced-motion still frame, pauses when hidden or off-screen;
  - a clickable distribution driving a drill-down;
  - weekly volume with anomaly beacons;
  - a category × priority matrix with cells under 10 tickets blank;
  - the findings list.
- **Honest-data note:** each category maps to exactly one team in the demo data, so the plan's category × team view was replaced by category × priority.
- **Measured:** 60 fps at 0.7 ms per frame (Intel UHD); light, dark, 390 px mobile and reduced motion all with 0 errors; 0 third-party requests.
- **Smoke test:** the Overview selector now accepts lab readouts (same minimum of 3), and same-origin `blob:` URLs are exempt from the external-request check. It passes fully against the branch.
- Tests: 81 passed (new `tests/test_lab.py`: palette contrast, no blue/violet/pink, a dependency-free core under 20 KB with fallbacks, no external URLs, v2 API present, Overview renders real numbers).
- **Waiting for approval** before rolling the design out to the other 8 pages.

## 2026-12-04 — Phase 4 rollout, milestone 1: global Lab design system (branch `feature/intelligence-lab`)
- Approved by the user: roll the Lab out to all pages. `main` and production stay unchanged; `b1fe63a` (on the branch) only touches the smoke script, DEPLOYMENT.md and PROGRESS.md.
- **No indigo or violet left:**
  - `config.toml`: primary = safety orange; every badge colour slot remapped (green = positive, gray = neutral, blue slot = charcoal, red/violet = signal orange, orange = signal ink); square radii;
  - new logo (orange tile + full name on a charcoal plate, over 15:1 in both themes), mark and favicon;
  - a test scans config, CSS and SVGs for blue, violet and pink hues.
- `theme.css` tokens and `ui._PALETTE` now use the Lab palette. `lab.css` loads on every page with a global layer: Lab page header (indexed mono eyebrow, oversized title, the disclosure kept), angular panels for cards, readout-style KPIs, mono section rules, orange primary buttons with charcoal text (5.0:1; white would be 3.7:1), an orange theme switcher and active states, square inputs, tables and expanders.
- **Bug fixed:** the theme-sync script read the app background, which the Lab stylesheet now paints from the theme attribute itself (a feedback loop that left dark mode reported as light on some pages). It now reads Streamlit's text colour.
- Shared chart style: monospace, dotted technical grid, ink for neutral bars, orange only for attention.
- Verified: all 9 pages in light, dark and 390 px mobile with 0 exceptions, 0 overflow, correct theme, 0 external requests, 0 console errors.
- Tests: 83 passed. The design tests were updated to the Lab rules: sentiment marks at least 3:1, chart accent at least 4.5:1, badge text at least 4.5:1, no indigo or violet.

## 2026-12-04 — Phase 4 rollout, milestone 2: Monitor pages
- **Dissatisfaction tracker → "Dissatisfaction monitor":**
  - an attention queue: the real open, highly-unsatisfied tickets (27), most signals first, each a keyboard-focusable button opening its case;
  - a worklist (filters, readouts, table) beside it;
  - a `[CASE]` file below.
  A table selection takes over from a queue pick.
- **Recurring issues → "Issue intelligence":**
  - an issue map: x = share of a group's tickets in its busiest week, y = dissatisfied share, square size = tickets, flagged groups in orange. The dotted guide lines are exactly the flag thresholds (40% in one week; 10 points above all tickets), with CHRONIC and INCIDENT-LIKE corners;
  - clicking a group opens it in Inspect;
  - lead cards beside the map. Only flagged groups are labelled on the map; hover and the table name them all.
- **Trends & anomalies → "Signal timeline":** an instrument strip (period, view, "Full period"). Dragging across the timeline zooms the whole page to those dates; the date picker remains the keyboard route. Anomalies are still detected on the full period.
- **Bug found and fixed:** clicking the issue map raised `KeyError: 0`, because a selection built from a NumPy array arrives as an index-keyed mapping. A shared `ui.selected_customdata()` reads both forms (regression test added) and is used by Overview and Recurring.
- KPI values no longer truncate in narrow columns (they wrap and scale to the card width); checked at 1440, 1024 and 390 px.
- Verified in the browser: queue to case by keyboard; map click opens group #6; brushing zooms to 19 Jul – 6 Sep and "Full period" restores it; Monitor pages in light, dark and mobile with 0 exceptions, 0 overflow, 0 external requests and 0 console errors.
- Tests: 84 passed. One earlier full run took 25 minutes with 2 failures; it didn't reproduce (those tests passed alone in 8 s and in two later full runs of 28 s and 40 s), so it was treated as transient machine load.

## 2026-12-05 — Phase 4 rollout, milestone 3: Investigate pages
- **Analyse text → "Analysis console":** the input console sits beside the Sentinel Core. Pressing Analyse puts the core into its **analysis state while the engine really scores the text**; it then re-renders with the ring set to the **actual mix of the analysed messages** ("ring = your N messages"; before any analysis it shows the demo ticket mix). VADER scores in milliseconds, so the analysis state is held for at least 0.8 s to be perceptible (stated in the code); with RoBERTa the real scoring time dominates. Result readouts sit above two-column result cards, with the scoring time shown.
- **Ticket explorer → "Case investigation":** each case file now has a timeline built from the ticket's own timestamps (opened, customer comment, resolved, closed, with elapsed time between steps). Steps not yet reached are shown as "pending", never invented. It is vertical in narrow panels and on phones. The tracker case file gets the same timeline.
- Verified in Chrome: core label "demo ticket mix" → "analysing 4 message(s)…" → "your 4 message(s)", legend 50% positive / 50% neutral (the real VADER results), 4 result cards, 0 errors; explorer timeline opened 29 Nov 21:23 → resolved +16 h → comment +17 h → closed pending. Explorer, Analyse and Tracker in light, dark and mobile: 0 exceptions, 0 overflow, 0 external requests.
- **Dev note:** the auto-reload dev server does not reliably reload edited modules such as `ui.py`; restart it after module changes.
- Tests: 84 passed.

## 2026-12-05 — Phase 4 rollout, milestone 4: Research, Evaluation, About
- **Real-data insights → "Research intelligence":**
  - a method sheet column (dataset, licence, sample, model, rules, intervals, suppression) beside the evidence (distribution with CIs, daily share);
  - a full-width "read first" disclosures strip;
  - the brand ranking is now a dot-and-whisker chart with **95% Wilson intervals computed from the published counts**; orange marks brands whose whole interval lies above the overall share;
  - a new **model agreement matrix** (stored RoBERTa vs live VADER on the same 6,000 tweets) from the published aggregate, labelled as agreement, not accuracy.
- **Model evaluation → "Validation protocol":** a status card with protocol steps beside a batch-composition bar for `twcs_batch_20261130`: 268 random (representative) · 182 enriched (diagnostic) · 50 pilot (excluded). These are the batch facts verified in Phase 3 step 2. Metrics still render only when a complete evaluation report exists.
- **About → "Product architecture":** an interactive architecture diagram with a keyboard-accessible stage selector. It marks LOCAL vs PUBLIC zones with the public export as the privacy boundary; the selected stage shows what it does and its code modules.
- Verified: the three pages in light, dark and mobile with 0 exceptions, 0 overflow and 0 external requests.
- Tests: 84 passed.

## 2026-12-05 — Phase 4 rollout complete (awaiting approval to merge)
- All nine pages use the Lab design system, each with its own layout (see `docs/design/intelligence_lab_proposal.md` section 8).
- **Final checks:**
  - 84 tests passed;
  - the Playwright smoke test passes fully (9/9 pages, the Analyse flow, explorer search, theme switch and persistence, 0 overflow at 375 px, 0 external requests);
  - 9 pages × light / dark / mobile are clean.
- **Performance:**
  - core 60 fps at about 0.6 ms per frame on integrated graphics, paused off-screen;
  - page JS heap about 33 MB; server about 263 MB;
  - Recurring issues takes 7.8 s on its first visit (clustering, then cached).
- Branch `feature/intelligence-lab`; `main` (`b1fe63a`) and production (`8f1a3a3`) untouched. Nothing merged or deployed.

## 2026-12-05: Intelligence Lab merged and verified in production
- `feature/intelligence-lab` was fast-forwarded into `main` (`8f1a3a3..8ca399b`) and pushed. Community Cloud redeployed `8ca399b`.
- **Smoke test now works through the public URL.** `scripts/smoke_e2e.py` used to open the internal frame URL `/~/+/`, which answered HTTP 400 for a while after a wake-up and later answered 200 again.
  - The script now opens the top-level URL, finds the app iframe, and runs every existing check inside it.
  - It wakes a sleeping app, waits out the wrapper's loading screens, and prints diagnostics and saves a screenshot if the app never loads.
  - It records which document made each cross-origin request. Locally, any cross-origin request still fails the run. On Community Cloud, the app frame must make none, except the two platform telemetry hosts, which are reported. Wrapper requests are reported separately.
  - New assertion: Model evaluation must stay pending, with no accuracy figure, until human labels exist.
  - New measurement, not asserted: the Sentinel Core frame rate.
- **Production result** (commit `8ca399b`):
  - all 9 pages pass;
  - explorer search and Analyse text pass;
  - theme switch and persistence pass;
  - evaluation stays pending;
  - no overflow at 375 px or at 390 px;
  - 0 cross-origin requests from the app's code;
  - first load 12.3–15.0 s with the app awake;
  - core 45.7–60.7 fps at 0.6–0.76 ms per frame. One run measured during first render gave 10.7 fps.
  - Local run: passes fully.
  - Full details are in `docs/VERIFICATION.md` §10.
- **Limitations documented:**
  - the hosted page makes third-party requests through the platform (telemetry and the wrapper's analytics);
  - the app sleeps after 12 hours, with about 45 s to wake;
  - the first clustering visit takes about 8 s;
  - the direct frame URL is unreliable;
  - accuracy still needs human annotation.
- The About page's privacy line now says "no third-party requests from the app's code" and mentions the platform's own telemetry.
- No changes to analytics, datasets, models or the evaluation method.

## 2026-12-05: Phase 5 functional audit, group 1 (honest analytics)
- **Audit:** `docs/PHASE5_FUNCTIONAL_AUDIT.md`. Confirmed bugs, weaknesses, feasibility and a prioritised roadmap, with reproducible examples.
  - Root cause of "This is my third complaint. Resolve ASAP." showing as Positive: VADER scores "resolve" at +1.6, outweighing "complaint" at −1.2. The rule layer then discards its escalation and urgency signals because the model did not say negative.
- **Group 1 implemented** (branch `feature/phase5-honest-analytics`; no prediction, model, rule or dataset changes):
  - **Customer sentiment needs a customer comment.** The 113 tickets without one were being scored on their problem description, and 94% came out "dissatisfied".
    - They are now `no_feedback` with a separate `issue_tone`, and every dissatisfaction share uses the 887 tickets with feedback as its denominator.
    - Overview "Dissatisfied" 55% → 50%. Highly unsatisfied 277 → 269. Open highly unsatisfied 27 → 26. The same 3 anomaly weeks are flagged.
  - **Synthetic-data honesty.** The SLA and reopen findings say the association is built into the generator. Median resolution is reported with the count of open tickets it excludes. Open-ticket ages are explained as a generator artefact.
  - **Needs review.** Text signals are checked on every message. When the model is not negative but at least 2 signals fire, the message is flagged for a person; the label is never changed. Shown on Analyse text, in the case file and as a tracker option (0 demo comments qualify).
- **Tests:** 92 passed (8 new; 3 updated for the new `no_feedback` contract). The local smoke test passes: 9/9 pages, 0 exceptions, 0 external requests, no overflow at 375 px, theme persists.
- **Group 1 completion pass:**
  - Fixed a Trends crash on periods with no customer comments (introduced by the new denominator; now an explanatory empty state).
  - Made the remaining dissatisfaction labels say "with feedback".
  - Added synthetic-data disclosures where SLA, reopen and age figures appear (Overview inspect panel and matrix, tracker queue, Recurring reopened column, Trends waves).
  - Tracker rows show "needs review" beside the unchanged sentiment.
  - Tests: 97 passed (5 new: Trends empty-state regression, Analyse review flag, stored sentiment unchanged by the flag, monthly share without feedback, end-to-end review flag).
  - Local smoke test: 9/9 pages, 0 exceptions, 0 external requests, no overflow, theme persists, evaluation pending.

## 2026-12-05: Phase 5 group 2 (core intelligence)
Branch `feature/phase5-honest-analytics`, not merged or deployed. No prediction, model, rule or dataset changes. Details: `docs/PHASE5_FUNCTIONAL_AUDIT.md` §10.
- **Ticket ordering uses ITSM priority and SLA, not customer sentiment.**
  - One shared `sort_tickets` drives the tracker, its attention queue and the Ticket Explorer.
  - Follow-up order: open → P1–P5 → SLA breached → hours past SLA. Dissatisfaction only breaks ties. "Customer dissatisfaction" is its own sort mode.
  - Deterministic tie-break by ticket number. The Explorer keeps "Newest first" as its default.
  - Tracker rows show P-rank and SLA status.
- **Recurring issues v2:**
  - TF-IDF on normalised text, then average-linkage clustering with an automatic, most-stable cut.
  - Deterministic numbering; the representative ticket is the medoid.
  - Demo result: 16 groups, matching the generator's issue templates exactly (V 1.0, up from 0.909 with k-means k=12). This is structure recovery on synthetic text, not a real-world claim.
  - A fixed group count remains available.
- **Recurring first visit:** profiled first. The cost is the scikit-learn import, not the clustering. The libraries are now imported in the background after the first page renders.
  - Typical path (Overview, then Recurring): 8.6–10.8 s → 1.6–5.0 s in the same-day A/B.
  - Opening Recurring directly as the first page is unchanged.
- **Tests:** 150 passed (53 new).

## 2026-12-05: Phase 5 groups 1–2 deployed to production
- `feature/phase5-honest-analytics` fast-forwarded into `main` at `a98bd73` and pushed.
- **Incident:** after the push, every page showed `ImportError` (`from common import runtime, warm_up_grouping`).
  - The cause: Community Cloud updated the files but kept the old `common.py` and `queries.py` loaded in memory, because `fileWatcherType = "none"`.
  - Fixed by **Reboot app** in the Community Cloud dashboard. No code change was needed.
  - `docs/DEPLOYMENT.md` now requires a reboot after every deployment that changes Python code, and explains how to verify.
- **Production verification after the reboot:**
  - Smoke test: 9/9 pages, 0 exceptions, `all_ok: true`.
  - Feature checks:
    - ITSM order: the queue is P1 → P2 → P3, and the Explorer lists P1 first.
    - SLA order: breached first, then the longest overdue.
    - Recurring: 16 groups, each with a most representative ticket.
    - No feedback: 113 tickets labelled as such, and the 887 denominator is shown.
    - The review example stays Positive with "Needs review".
    - Evaluation is still pending.

## 2026-12-05: Phase 6 (human evaluation workflow)
Branch `feature/phase6-human-evaluation`, not merged or deployed. No model, rule, prediction or dataset changes. Method: `docs/EVALUATION_METHODOLOGY.md`.
- **Audit of the real files:**
  - Batch `twcs_batch_20261130`: 500 tweets (300 random, 200 enriched).
  - A1 and A2 sheets: the same 500 items with identical text, in the same order and with the same 50 pilot rows. Item codes map one-to-one to the key.
  - **Labels: 0/500 for A1 and 0/500 for A2.** The database `annotations` table is empty.
  - The batch was drawn with run 2 (rules v1). Stored predictions are run 4 (rules v1.1, a bug fix made before any labels existed). 0 of 500 batch items changed category.
- **New `annotation-status` command** (read-only):
  - per-annotator progress, for the pilot and main round;
  - invalid labels, with row numbers;
  - detection of deleted, added or duplicated rows, changed codes, pasted-over text and re-sorting;
  - a same-items check and an overall stage;
  - hash-keyed backups of sheets that contain labels;
  - `--publish` writes a counts-only `app_data/annotation_status.json`.
- **Safer workflow:**
  - `annotation-pack --force` refuses if any sheet holds labels.
  - Labels are matched regardless of case and separator ("Highly unsatisfied"); other spellings are rejected, never guessed.
- **Agreement:** an A1×A2 confusion matrix, per-category specific agreement and ranked disagreement pairs, added to κ (bootstrap CI) and the local disagreement file.
- **Model metrics:**
  - macro precision and recall, added to accuracy (Wilson CI), macro-F1, per-class figures and the confusion matrix;
  - a text classification report;
  - the label mapping written into every report;
  - a leakage check (batch run versus evaluated run);
  - partial runs marked preliminary and never published.
- **Model evaluation page:** annotation progress per annotator, evaluation-set size, agreement shown as "Pending", the label mapping, and limitations and threats to validity. When a complete evaluation exists, it also shows macro precision and recall, the annotator confusion matrix and per-category agreement. It still shows no metrics today.
- **Tests:** 150 → 176 passed (26 new). The local smoke test passes (9/9 pages, evaluation pending).

## 2026-12-05: Phase 6 deployed; annotation readiness
- **Production:** `main` = `83c6c5f`, deployed with a dashboard reboot.
  - Smoke test: 9/9 pages, 0 exceptions, `all_ok: true`.
  - The Model evaluation page shows A1 0/500, A2 0/500, agreement Pending, and no metrics.
  - Phase 5 features (ITSM and SLA order, 16 groups, 113 no-feedback tickets, Needs review) are still correct.
  - Details: `docs/VERIFICATION.md`.
- **Readiness audit** (counts only, no text or labels read out): both sheets match, the pilot is rows 1–50, and the main round is 268 random + 182 enriched. Predictions are hidden, private files were never committed, the status command works, and the overwrite guard and backups were verified on a temporary copy. The real files were byte-identical afterwards.
- **Problem found:** a sheet saved from Excel as plain "CSV" stops the checker with `UnicodeDecodeError`. Annotators are told to save as "CSV UTF-8". A friendlier error message is a possible small code fix.
- **New `docs/ANNOTATION_HANDOVER.md`:** what annotators receive, the labels, the pilot, the independent main round, saving and returning sheets, progress checks, and what must not be discussed.
- **Remaining:**
  1. Issue the sheets and complete the pilot (and a v2 of the guidelines if needed).
  2. Complete the independent main round, 450 rows per annotator.
  3. Run `evaluate`, with optional adjudication.
  4. Run `export-public`, then deploy and reboot.
  - No accuracy can be stated before then.

## 2026-12-05: Phase 7, Claude-assisted evaluation (AI reference, private)
- **What:** Claude (claude-opus-5-5) labelled all 500 tweets in `twcs_batch_20261130` with the v1 guidelines (four categories plus unclear), each with a confidence level and a short reason. Claude then compared its labels with the stored system predictions.
- **This is not human validation.** Claude's labels are an AI-generated reference. Its figures are agreement with Claude, not accuracy, and must not be quoted as human-validated accuracy or annotator agreement. They are not published, and the Model evaluation page is unchanged.
- **Blinding:** Claude labelled from a copy holding only row, item code and masked text, in 10 validated batches of 50. The labels were frozen with a SHA-256 hash before any prediction was read. The random (268) and enriched (182) main-round subsets are reported separately; the pilot rows are supplementary.
- **Results and files:** kept private in `data/ai_evaluation/` (git-ignored): the report, the frozen labels and manifest, the comparison and error examples, and the scripts.
- **Unchanged:** the A1/A2 sheets (still 0/500), the answer key, the model, the rules and the predictions. Hashes match before and after. Tests: 176 passed.
- **Caution:** Claude has read this batch. Its labels must never reach the human annotators, and rules must not be tuned on these items, or the human evaluation loses its independence.

## 2026-12-05: Phase 8, rules v1.2 (developed on branch `feature/phase8-model-improvement`; merged and deployed, see next entry)
- **Model unchanged.** The pretrained RoBERTa model and its probabilities are the same; re-scoring reproduced every model label, with p(negative) within 5e-6. Only the highly unsatisfied vs negative rule changed.
- **Rules v1.2:** a model-negative text is escalated on ONE decisive cue (strong profanity, shouting or a run of angry emoji, a threat to leave or escalate, intense wording) or on at least 3 supporting cues together (p(negative) ≥ 0.85, harsh words, strict repeated contact, exclamation runs, mild profanity). v1.1 escalated on any 2 of 7 signals, so an "again" or an exclamation mark plus model negativity was enough.
- **Non-English caveat:** `likely_non_english` (no dependency) sets `non_english` on each result, and the Analyse page warns that the label is unreliable. The category is never changed.
- **Unchanged:** Needs review (the v1 signals, ≥ 2), the ITSM priority and SLA ordering logic, the annotation files, the frozen Phase 7 labels, and old prediction runs (new runs 6 and 7 were added).
- **Evidence:** development metrics only, against Claude's AI-reference labels on 400 TWCS tweets disjoint from the evaluation batch; rules were built on the tune half and reported on the held-out test half. False highly unsatisfied escalations fell from 10 → 6 (random stratum) and 15 → 3 (escalation region), with more missed severe cases (9 → 11, 9 → 14). Agreement rose from 71.3% → 73.0% and 66.2% → 75.7%; McNemar p = 0.80 and 0.19, so neither is statistically significant. Details: `docs/MODEL_IMPROVEMENT.md`.
- **Investigated, not changed:** sarcasm (too little evidence for a safe rule) and the neutral/negative boundary (a confidence threshold did not help).
- **Effect on stored predictions:** TWCS highly unsatisfied 1,041 → 526 of 6,000; demo tickets 306 → 207 of 1,887 texts. The synthetic comments now match their generator's intended tone for negative vs highly unsatisfied. That is a design check, not an accuracy claim.
- **Tests:** 176 → 206 passed (30 new). The local smoke test passes (9/9 pages, `all_ok: true`). `app_data/` was re-exported (synthetic demo DB, aggregate TWCS summary).

## 2026-12-05: Phase 8 deployed; final readiness audit and documentation
- **Deployed:** `main` = `e9ddf64` (rules v1.2) on Community Cloud, rebooted and verified: smoke test 9/9 pages, 0 exceptions; About shows v1.2; evaluation still pending (A1 0/500, A2 0/500). Recorded in `docs/VERIFICATION.md` (`6e7b5f7`).
- **Audit:** the docs were checked against the deployed state. Stale items fixed (documentation only; no application, model, rule, data or annotation changes):
  - the README described Render plus a custom domain as the deployment;
  - HANDOVER §5–10 still said 27 tests, "not pushed" and the Render plan;
  - the VERIFICATION header read as current;
  - the TWCS validation log stopped before processing;
  - the synthetic-ticket status still gave v1.1.
- **New:**
  - `docs/PROJECT_REPORT.md`: the consolidated report for review. It publishes the Phase 7 aggregate AI-reference figures for the first time, clearly labelled as not human-validated.
  - `docs/DEMO_SCRIPT.md`: a 5–7 minute walkthrough.
- **Open:**
  - the code licence (the user's choice);
  - mentor confirmation of TWCS non-commercial use;
  - the human annotation (0/500).
- **Tests:** 206 passed.

## 2026-12-16 to 2026-12-18: real TWCS records in ServiceNow, scored in full
- **Requirement:** the mentor asked for real records in an actual ITSM platform, as many as the dataset holds. Approval was reported by the user on 2026-12-16.
- **Built:** 786,846 incident records, one per customer-opened TWCS conversation. The 500-tweet evaluation batch is excluded. Records are private under `data/twcs_servicenow/`.
- **ServiceNow PDI:**
  - pilot of 18 records, then 16 parts;
  - 786,846 incidents, 0 transform errors, every incident verified against the source.
- **Fixed in the platform:** CSV encoding (switched to XLSX), emoji overflow in staging and in the 160-character short description (2,739 corrected), and a missing index on `task.correlation_id` (about 10× faster).
- **Scored:** 1,573,692 predictions in `data/db/twcs_servicenow.db`.
  - 592,128 were scored on the laptop's CPU and 981,564 on a Colab T4 GPU, using the app's own engine.
  - The GPU results are identical to the laptop's on 2,000 calibration texts and on 54,528 overlapping texts.
- **Customer sentiment** (predictions): 62.3% dissatisfied and 8.6% highly unsatisfied.
- **Data fix:** timestamps are stored as naive UTC. A trailing `Z` had broken the app's date arithmetic; the converter and the private database were updated. The instants are unchanged.
- **App check (local, full set):** Overview, Tracker, Explorer and the other pages work.
  - Recurring issues runs out of memory (dense TF-IDF on 786,846 texts).
  - The Trends anomaly cards fail, because TWCS has no subcategory.
  - Several labels assume the synthetic demo.
  - These are recorded, not fixed: fixing them needs app code changes.
- **Docs:** new `docs/ITSM_PLATFORM.md`; README, PROJECT_REPORT, FINALISATION, HANDOVER and twcs_provenance updated. No app code, model, rules, public data or evaluation files were changed.

## 2026-12-21: the app's TWCS data now comes from ServiceNow
- **Exported:** all 786,846 TWCS incidents through the ServiceNow REST Table API, in 787 count-checked ranges. Private file `data/twcs_servicenow/export/servicenow_incidents_full.ndjson.gz`, sha256 `8da52e34…`.
  - A first attempt that paged with "greater than the last ID" returned repeated pages, so it was discarded.
  - The laptop slept on battery mid-export; the run resumed after sign-in.
- **Checked:** 0 field differences from the imported files. The ingest CSV built from the export is byte-identical to the one the predictions were scored from.
- **Switched:** `settings_twcs.yaml` now reads `ingest/twcs_tickets_from_servicenow.csv`. `ingest-tickets` reloaded 786,846 tickets, and `score` had nothing pending.
- **Docs:** `docs/ITSM_PLATFORM.md` §4a. No app code, model, rules or public data changed.
