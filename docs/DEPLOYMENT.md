# Deployment Guide

**Recommended (₹0): Streamlit Community Cloud** — section A below. The app runs on a free `*.streamlit.app` address, with no domain, card or secrets needed.

**Alternative: Docker on Render**, sections 1–7. Render's free tier is too small for the transformer, and a custom domain costs money, so this path is **optional** and only needed for RoBERTa live analysis or your own domain.

## A. Streamlit Community Cloud (free)

**Facts from the Streamlit docs (checked December 2026; they may change without notice):**
- Resources are shared: 0.078–2 CPU cores, 690 MB–2.7 GB memory, up to 50 GB storage.
- Apps sleep after 12 hours without traffic. Any visitor can wake one with one click.
- Python 3.12 is the default; any version still receiving security updates can be chosen.
- `streamlit run` is executed from the **repository root**. The entrypoint may sit in a subfolder.
- Dependencies are read from a file next to the entrypoint first, then from the root. Installation uses uv, with pip as the fallback.
- A public repository gives a public app. One private app is allowed at a time.

**How this repository fits:**

| Item | Setting |
|---|---|
| Main file | `app/streamlit_app.py` |
| Python | **3.12**, under *Advanced settings* |
| Dependencies | `app/requirements.txt`, used automatically because it sits next to the entrypoint. It has no torch/transformers |
| Secrets / env vars | None needed |
| Config | `.streamlit/config.toml` at the repo root (production settings: no file watcher, no error details for visitors) |
| Data | `app_data/` only, read in place (public mode: no `data/` in the repository) |
| Live analysis | VADER, detected automatically because torch/transformers are not installed; the app says so on Analyse text. Dashboards show the stored RoBERTa predictions |

**Steps:**
1. Push `main` to GitHub. This is already done; the repository is public.
2. Sign in at <https://share.streamlit.io> with GitHub. Choose **Create app → Deploy a public app from GitHub**.
3. Select the repository, branch `main`, and main file `app/streamlit_app.py`. Under *Advanced settings*, set Python to **3.12**. Leave secrets empty.
4. Deploy. In the build log, check that **no `torch` or `transformers`** are installed, which confirms `app/requirements.txt` was used.
5. Smoke test on the `*.streamlit.app` URL:
   - all 9 pages open;
   - Analyse text shows the *VADER lexicon baseline* badge and info note;
   - Model evaluation shows "pending".

**Verified locally (2026-12-04)**, by imitating Community Cloud: a clean Python 3.12.16 environment with only `app/requirements.txt` installed via uv, `streamlit run` from the repo root, no env vars except `SA_MODE=public`.
- 73 tests passed.
- All 9 pages opened with 0 errors.
- VADER was selected automatically.
- About 230 MB of memory after visiting every page.
- **Not verified:** a real Community Cloud build (Linux, its own uv run). Check the build log on first deploy.

**Updating:** push to `main`. Community Cloud pulls the new code automatically, but **reboot the app after every deployment that changes Python code** (see below).

**Reboot app after deployment.**
- **Why it is needed.**
  - `.streamlit/config.toml` sets `fileWatcherType = "none"`, so the running server never reloads a module it has already imported.
  - After a push, Community Cloud updates the files on disk without restarting the Python process. Pages and the entry script are read fresh on each run, but shared modules stay in memory at their old version. These include `app/common.py`, `app/ui.py` and everything under `src/sentiment_agent/`.
  - New code can then call something the stale module doesn't have, and the whole app fails.
  - This happened on 2026-12-05. After `a98bd73` was pushed, every page showed `ImportError` at `from common import runtime, warm_up_grouping` until the app was rebooted.
  - Changes to Markdown or other files the app doesn't import don't need a reboot, but rebooting is harmless.
- **How to reboot.**
  1. Sign in at [share.streamlit.io](https://share.streamlit.io) with the GitHub account that owns the app.
  2. Find the app (`sentimentanalysisagent`), open its **⋮** menu and choose **Reboot app**. Alternatively, open the app, choose **Manage app** in the lower right, then **⋮ → Reboot app**.
  3. Wait about a minute. The process restarts and imports every module fresh from the latest commit on `main`.
- **How to verify the latest deployment is running.**
  1. `git rev-parse origin/main` shows the commit you expect.
  2. Open the public URL and check that a change only that commit contains is visible, for example new text on the About page. The app has no version-hash display, so this is the check.
  3. Run the browser smoke test (below) against the public URL. It must end with `"all_ok": true` and 0 exceptions on all nine pages. An `ImportError` or `AttributeError` on every page means the reboot did not happen.
  4. If the app still shows an error after a reboot, check the logs under **Manage app**. To roll back, push a revert commit to `main` (never force-push) and reboot again.

**Browser smoke test.** Run it against a local app or the deployed URL:
```
pip install -r requirements-smoke.txt     # Playwright only; uses the installed Google Chrome
python scripts/smoke_e2e.py --url https://<your-app>.streamlit.app --out reports/verification/screens
```
It fails if:
- any of the 9 pages shows an exception, has no title, or is missing its charts or tables;
- the Analyse text flow breaks, or visitor text is rendered as Markdown;
- the app makes **any request to another origin** (on Community Cloud, platform-injected telemetry and the wrapper page's own requests are reported separately and do not fail the run; see below);
- Model evaluation shows an accuracy figure, or stops saying it is awaiting human labels;
- explorer search doesn't narrow the results;
- the theme switch doesn't apply or doesn't persist;
- any page scrolls sideways at 375 px.

Console 404s for `/<page>/_stcore/health` are Streamlit's own base-path probe when a sub-page URL is opened directly. They are harmless.

**On Community Cloud, pass the public top-level URL** (`--url https://<app>.streamlit.app`). That page is Community Cloud's wrapper, which embeds the app in an iframe at `/~/+/`. The script finds the frame and runs every check inside it. It wakes a sleeping app with the platform's own button and waits out the loading screens; if the app never becomes ready, it exits with code 2, prints diagnostics (frames, visible text, last error) and saves `failure-<page>.png`. Don't use the frame URL itself: it answered HTTP 400 for a while after a wake-up on 2026-12-05. An old-style `.../~/+` argument is rewritten to the top-level URL.

**Production result (2026-12-05, commit `8ca399b`):** all checks pass, and the app's own code makes 0 cross-origin requests. The hosted page as a whole does make third-party requests through the platform (telemetry in the app frame, analytics in the wrapper). Details, measurements and platform limitations are in `docs/VERIFICATION.md` §10.

**Earlier deployed result (2026-12-04, before the script told app and platform requests apart):**
- All app checks pass: 9/9 pages, 0 exceptions; Analyse text on VADER; explorer search; theme switch and persistence; no overflow at 375 px; evaluation pending; no tweet text, handles or IDs on any page; no data files served over HTTP.
- **The external-request check fails because of the platform, not the app:**
  - Inside the app frame, Streamlit's usage telemetry posts to `data.streamlit.io` and a Fivetran webhook. It sends page-view events with an anonymous ID, browser details and the page URL. It runs although `.streamlit/config.toml` sets `gatherUsageStats = false`, so the platform appears to override that setting.
  - The top-level `*.streamlit.app` wrapper also loads Google Tag Manager, Google Analytics, DoubleClick, Segment, Heap and Statuspage.
  - None of this comes from the app's code, and it can't be turned off on the free tier. The local and Docker deployments make no third-party requests.

Passed locally on 2026-12-04 (Chrome 158, Playwright 1.65.3).

## 0. What gets deployed (and what never does)

| Shipped in the image | Never shipped or committed |
|---|---|
| `src/`, `app/`, `config/`, `.streamlit/` | `data/` (raw TWCS, processed samples, annotation sheets, local DB) |
| `app_data/demo.db`: 1,000 **synthetic** tickets and their predictions | Any tweet text, tweet IDs or author IDs |
| `app_data/twcs_research_summary.json`: **aggregate** numbers only | Secrets: `.env`, `.streamlit/secrets.toml` |
| `app_data/evaluation_latest.json`: metrics only, once labels exist | `logs/`, `reports/` |

These rules are enforced in three places:
- `.gitignore` keeps the data out of the repository.
- `.dockerignore` keeps it out of the image.
- `export-public`, which builds `app_data/`, refuses to write a demo DB that contains TWCS rows or annotations.

## 1. Before the first deploy (local)

```bash
pip install -r requirements-dev.txt
python -m pytest -q                       # all tests must pass
python -m sentiment_agent build-all       # local pipeline (needs data/raw/twcs)
python -m sentiment_agent export-public   # refresh app_data/
SA_MODE=public streamlit run app/streamlit_app.py   # check exactly what the public site will show
```

## 2. Push to GitHub
Repository: `https://github.com/riyaullas/sentiment-analysis-agent` (public; contains GitHub's initial commit only).
The build is prepared as a fast-forward commit on top of that initial commit.
- **Option A (preferred):** install the Claude GitHub App on this repository, then Claude pushes `main`.
- **Option B (manual):** in a clone of the repo, run
  `git pull <path>/sentiment-agent-push.bundle main && git push origin main`.

Then confirm on GitHub that no `data/`, `*.csv`, `*.parquet` or `.env` files are present.

## 3. Create the Render service (from GitHub)
1. Sign up at https://render.com with GitHub and authorise access to the repository.
2. **New → Blueprint**, select the repository. Render reads `render.yaml`:
   - Docker web service, `plan: standard` (1 CPU / 2 GB; new plan ID `1c-2g`);
   - region Singapore; health check `/_stcore/health`; auto-deploy from `main`;
   - **no persistent disk** (see Persistence).
3. Click **Apply**. The first build installs CPU-only PyTorch and downloads the model into the image.
   It has not yet been run on Render's builders (see the caveats in `docs/VERIFICATION.md`). Watch the build log.
4. Open `https://sentiment-analysis-agent-xxxx.onrender.com` and run the browser smoke test against it:
   `python scripts/smoke_e2e.py --url https://<service>.onrender.com`

**Plans (Render docs, December 2026):**
- Starter: 512 MB, 0.5 CPU. Standard: 2 GB, 1 CPU. Nothing in between.
- Check https://render.com/pricing for current prices.

**Memory (measured; see `docs/VERIFICATION.md`):**
- The transformer runs at 2 GB, with a peak of about 1.0 GB under 5 concurrent sessions.
- At 512 MB the transformer is OOM-killed. The app now detects a memory limit below 1 GB and uses VADER instead.
- For the Starter plan, set `SA_BACKEND=vader` explicitly.

**Persistence:**
- The public app is **read-only**. It opens SQLite in read-only mode, and *Analyse text* stores nothing.
- All data is baked into the image, so restarts and redeploys cannot lose or corrupt it (verified).
- A Render disk would disable zero-downtime deploys, so none is attached.
- If write features are added later (they need authentication first):
  1. Attach a disk at `/var/data`.
  2. Set `SA_DB_PATH=/var/data/sentiment_agent.db`.
- The app then seeds the disk DB on first start and refreshes it when a redeploy ships new data. It never overwrites a DB that was modified at runtime. All of this is verified in Docker.
- Caveat: on Render the disk mount may be owned by root while the container runs as `appuser`. Check that the first start logs "Seeded …".

## 4. Buy the domain (optional, costs money: not needed for Community Cloud)
1. Check availability of `sentimentanalysisagent.com` at any registrar, e.g. Cloudflare Registrar, Namecheap or Porkbun.
2. Buy it in **your own** account, and turn on auto-renew and registrar lock.

## 5. Connect the custom domain (Render)
1. Render dashboard → the service → **Settings → Custom Domains → Add**:
   - `sentimentanalysisagent.com`
   - `www.sentimentanalysisagent.com`
2. Render shows the DNS records to create. Typically:
   - **Root (apex)** `sentimentanalysisagent.com`: an `A` record to Render's IP, or `ALIAS/ANAME` to `<service>.onrender.com` if the DNS provider supports it.
   - **www**: a `CNAME` to `<service>.onrender.com`.
   - Use exactly the values Render displays; they are authoritative.
3. Add those records at your registrar's or DNS provider's DNS settings. Remove any conflicting `A`/`AAAA` or parking records.
4. Back in Render, click **Verify**. DNS can take minutes to hours to propagate.
5. **HTTPS:** after verification, Render issues and renews TLS certificates automatically (Let's Encrypt). HTTP redirects to HTTPS.
6. Test both `https://sentimentanalysisagent.com` and `https://www.sentimentanalysisagent.com`.

## 6. Security and privacy checklist (before announcing the URL)
- [ ] `git ls-files | grep -E "data/|\.csv|\.parquet|\.env"` returns nothing.
- [ ] The public site shows **no tweet text** (Research page shows aggregates only).
- [ ] No upload or admin features are exposed. Ingestion, scoring and evaluation are CLI-only.
- [ ] The *Analyse text* box is length-capped (`SA_MAX_CHARS`), limited to 20 lines, and doesn't store input.
- [ ] Error details are hidden from visitors (`showErrorDetails = "none"`).
- [ ] No secrets in the repository. If any are added later, use Render **Environment** variables.
- [ ] The licence notice for TWCS (CC BY-NC-SA 4.0, non-commercial) is shown on the About and Research pages.
- [x] **Mentor has confirmed** that public, non-commercial internship use of TWCS aggregates is acceptable (reported by the user on 2026-12-16; see `docs/twcs_provenance.md` §5).
- [ ] The Docker image runs as non-root, and app code and data are read-only for the app user (verified).
- [ ] Visitor text is rendered as plain text, never as markdown or HTML (verified).
- [ ] `pip-audit` reports no known vulnerabilities (verified on 2026-12-01; re-run before release).

## 7. Updating the site
Push to `main` and Render redeploys automatically (`autoDeploy: true`). Render starts a new process for each deploy, so no reboot is needed there. On Community Cloud a reboot is needed (see "Reboot app after deployment" in section A). To refresh the data:
1. Run the pipeline locally.
2. Run `python -m sentiment_agent export-public`.
3. Commit `app_data/` and push.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SA_MODE` | `public` in Docker | `public` = only `app_data/` is used |
| `SA_DB_PATH` | unset (packaged read-only DB) | Only for a persistent disk; seeded/refreshed from `app_data/demo.db` |
| `SA_BACKEND` | `transformer` | `vader` for low-memory hosting |
| `SA_MODEL_PATH` | `/opt/model` in Docker | Local model directory |
| `SA_MAX_CHARS` | `1000` | Per-text input cap in *Analyse text* |
| `SA_MIN_TRANSFORMER_MB` | `1024` | Below this container memory limit, VADER is used instead of the transformer |
| `PORT` | `8501` | Set by the host |
