# Deployment Guide — GitHub → Render → custom domain (HTTPS)

Target: a public site such as `https://sentimentanalysisagent.com` serving the Streamlit app.
The domain name is a placeholder until it is purchased.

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

## 4. Buy the domain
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
- [ ] **Mentor has confirmed** that public, non-commercial internship use of TWCS aggregates is acceptable (still open).
- [ ] The Docker image runs as non-root, and app code and data are read-only for the app user (verified).
- [ ] Visitor text is rendered as plain text, never as markdown or HTML (verified).
- [ ] `pip-audit` reports no known vulnerabilities (verified on 2026-12-01; re-run before release).

## 7. Updating the site
Push to `main` and Render redeploys automatically (`autoDeploy: true`). To refresh the data:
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
